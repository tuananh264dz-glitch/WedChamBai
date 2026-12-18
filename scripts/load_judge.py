"""Run only on a fresh isolated Compose project. Never seed the live database."""
import argparse
import tempfile
import uuid
from pathlib import Path

RUN = """
import concurrent.futures, time, requests
from app.database import SessionLocal
from app.models import User, Problem, Testcase, Job, Submission, SubmissionResult
from app.security import create_access_token
from app.storage import put_object
from sqlalchemy import select, func
with SessionLocal() as db:
    assert not db.scalar(select(func.count(Job.id)))
    users = [User(username=f'load{i}', display_name=f'Load {i}') for i in range(sum(BATCHES))]
    db.add_all(users)
    db.flush()
    problem = Problem(slug='echo', title='Echo', owner_id=users[0].id)
    db.add(problem)
    db.flush()
    obj = put_object(b'42')
    for idx in range(1, CASES + 1):
        db.add(Testcase(problem_id=problem.id, idx=idx, in_hash=obj, out_hash=obj))
    if CONTEST:
        from datetime import timedelta
        from app.models import utcnow
        from app.contest_models import Contest, ContestProblem
        contest = Contest(slug="demo", title="Demo", rule="icpc", owner_id=users[0].id,
                          start_at=utcnow()-timedelta(minutes=5), end_at=utcnow()+timedelta(hours=1))
        db.add(contest)
        db.flush()
        db.add(ContestProblem(contest_id=contest.id, problem_id=problem.id, label="A", position=1))
    db.commit()

base = "http://127.0.0.1:8000/api/"
samples = {}

def fetch(i, name, path, method="GET", **kwargs):
    before = time.monotonic()
    response = requests.request(method, base + path, timeout=30,
        cookies={"pandacode_session": create_access_token(f"load{i}")}, **kwargs)
    response.raise_for_status()
    samples.setdefault(name, []).append(time.monotonic() - before)
    return response if kwargs.get("stream") else response.json()

def prepare(i):
    fetch(i, "register", "contests/demo/register", "POST")
    fetch(i, "tasks", "contests/demo/problems")
    fetch(i, "statement", "problems/echo?contest=demo")

def board(i):
    return fetch(i, "board", "contests/demo/scoreboard")["rows"]

def follow(pair):
    i, sid = pair
    path = f"submissions/{sid}"
    with fetch(i, "events", path + "/events", stream=True) as stream:
        for line in stream.iter_lines(chunk_size=1):
            if line.startswith(b"data:"):
                detail = fetch(i, "progress", path)
                if detail["verdict"] == "AC":
                    return sid
                assert detail["verdict"] in ("RUNNING", "QUEUED"), detail["verdict"]
                assert time.monotonic() - start < 360
    raise AssertionError("Stream ended without a result")

def send(i):
    data = dict(problem_slug="echo", language=LANGUAGE, code=CODE)
    if CONTEST:
        data["contest_slug"] = "demo"
    return fetch(i, "submit", "submissions", "POST", json=data)["id"]

offset = 0
for n in BATCHES:
    if CONTEST:
        with concurrent.futures.ThreadPoolExecutor(n) as pool:
            list(pool.map(prepare, range(n)))
            list(pool.map(board, range(n)))
    start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(n) as pool:
        ids = list(pool.map(send, range(offset, offset+n)))
    offset += n
    print(n, 'accepted_s', round(time.monotonic()-start,2), flush=True)
    assert len(set(ids)) == n
    if CONTEST:
        watchers = concurrent.futures.ThreadPoolExecutor(n)
        streams = watchers.map(follow, enumerate(ids))
        next_board = start + 10
    peak = 0
    while True:
        with SessionLocal() as db:
            states = db.scalars(select(Submission.verdict).where(Submission.id.in_(ids))).all()
            peak = max(peak, states.count("RUNNING"))
            if not set(states) <= {"AC", "RUNNING", "QUEUED"}:
                print(states, db.scalars(select(SubmissionResult.log).where(
                    SubmissionResult.log != "").limit(2)).all(), flush=True)
        if all(v == 'AC' for v in states) and len(states)==n:
            break
        assert time.monotonic()-start < 360 and set(states) <= {'AC','RUNNING','QUEUED'}, states
        if CONTEST and time.monotonic() >= next_board:
            with concurrent.futures.ThreadPoolExecutor(n) as pool:
                list(pool.map(board, range(n)))
            next_board = time.monotonic() + 10
        time.sleep(.1)
    with SessionLocal() as db:
        attempts = db.scalars(select(Job.attempts).where(Job.submission_id.in_(ids))).all()
        assert attempts == [1] * n, attempts
        results = db.scalar(select(func.count(SubmissionResult.id)).where(
            SubmissionResult.submission_id.in_(ids), SubmissionResult.verdict == "AC"))
        assert results == n * CASES, results
    print(n, 'all_AC_s', round(time.monotonic()-start,2), 'peak_running', peak, flush=True)
    if CONTEST:
        assert list(streams) == ids
        watchers.shutdown()
        with concurrent.futures.ThreadPoolExecutor(n) as pool:
            for rows in pool.map(board, range(n)):
                assert len(rows) == n and all(row["solved"] == 1 for row in rows), rows
        for name, times in samples.items():
            print(name, len(times), "median_ms", round(sorted(times)[len(times)//2]*1000),
                  "max_ms", round(max(times)*1000), flush=True)
"""

if __name__ == "__main__":
    from smoke_e2e import compose, free_port, wait_for_api
    parser = argparse.ArgumentParser()
    parser.add_argument("--contest", action="store_true", help="Simulate 10 contestants including SSE and scoreboard")
    parser.add_argument("--ten", action="store_true", help="Only run the 10-user burst")
    parser.add_argument("--cases", type=int, default=1)
    parser.add_argument("--language", choices=["python3", "cpp17"], default="python3")
    args = parser.parse_args()
    if args.cases < 1:
        parser.error("--cases must be positive")
    batches = (10,) if args.ten or args.contest else (10, 50, 100)
    code = ("print(input())" if args.language == "python3" else
            "#include <iostream>\nint main(){int x; std::cin >> x; std::cout << x;}")
    RUN = f"BATCHES={batches!r}; CASES={args.cases}; LANGUAGE={args.language!r}; CODE={code!r}\n" + RUN
    RUN = f"CONTEST={args.contest}\n" + RUN
    project = "oj-load-" + uuid.uuid4().hex[:10]
    port = free_port()
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / "override.yml"
        cfg.write_text(f"services:\n  backend:\n    ports: !override\n      - '127.0.0.1:{port}:8000'\n    environment:\n      DATABASE_URL: sqlite:///./data/online_judge.db\n      STORAGE_DIR: ./data/objects\n      SECRET_KEY: {uuid.uuid4().hex}\n")
        try:
            compose(project, cfg, "up", "-d", "--build", "backend", "judge")
            wait_for_api(f"http://127.0.0.1:{port}")
            compose(project, cfg, "exec", "-T", "backend", "python", "-c", RUN)
        finally:
            compose(project, cfg, "down", "--volumes")
