"""Kiểm tra kỳ thi trên SQLite tạm, không kết nối bộ chấm thật."""
import gzip
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import timedelta

from fastapi.testclient import TestClient

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))


def smoke(tmp):
    os.environ.update(DATABASE_URL=f"sqlite:///{tmp.as_posix()}/contest.db", STORAGE_DIR=str(tmp / "objects"),
                      AUTH_SECRET="test-only-auth-secret-with-32-characters", JUDGE_SECRET="test-only-judge-secret-with-32-characters",
                      ADMIN_EMAIL="admin@example.org")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from app import main as m
    from app.database import SessionLocal, engine
    from app.models import utcnow, Submission, SubmissionCode, Testcase

    with SessionLocal() as db:
        admin, a, b, d = [m.User(username=n, display_name=n, email=n+"@example.org", email_verified_at=utcnow())
                          for n in ("admin", "alice", "bob", "dung")]
        db.add_all([admin, a, b, d])
        db.flush()
        p, q = [m.Problem(slug=n, title=n, owner_id=admin.id, visibility="public", total_points=100)
                for n in ("one", "two")]
        db.add_all([p, q])
        db.flush()
        for problem in (p, q):
            db.add(Testcase(problem_id=problem.id, idx=1, in_hash="a"*64, out_hash="b"*64, source="manual"))
        db.commit()
    who = a
    m.app.dependency_overrides[m.current_user] = lambda: who
    now = utcnow()
    start = now - timedelta(minutes=90)
    path = "contests/demo"
    board = path + "/scoreboard"
    headers = {"Authorization": "Bearer " + os.environ["JUDGE_SECRET"]}
    with TestClient(m.app) as client:
        def req(method, url, status=200, **body):
            r = client.request(method, "/api/" + url, json=body or None,
                               headers=headers if url.startswith("internal/") else {})
            assert r.status_code == status, (method, url, r.status_code, r.text[:240])
            return r.json() if status != 204 else None

        def at(minutes):
            return (start + timedelta(minutes=minutes)).isoformat()

        data = dict(title="Kỳ thi", slug="demo", start_at=at(100), end_at=at(120), rule="icpc",
                    hide_problems=True, problems=[dict(problem_id=p.id, label="A")])
        req("POST", "contests", 403, **data)
        who = admin
        cid = req("POST", "contests", 201, **data)["id"]
        assert len(req("GET", path+"/problems")) == 1
        who = a
        req("POST", path+"/register")
        req("POST", path+"/virtual", 403)
        req("GET", path+"/similarity/"+str(p.id), 403)
        req("GET", path+"/problems", 403)
        req("GET", "problems/one?contest=demo", 403)
        req("GET", "problems/one", 404)
        assert all(r["id"] != p.id for r in req("GET", "problems"))
        who = admin
        req("PATCH", path, start_at=at(0), freeze_at=at(60))
        who = b
        req("GET", path+"/problems", 403)
        code = dict(language="python3", code="print(1)", contest_slug="demo")
        req("POST", "submissions", 403, problem_slug="one", **code)
        for who in (b, d):
            req("POST", path+"/register")
        assert req("GET", "problems/one?contest=demo")["id"] == p.id
        req("POST", "submissions", 403, problem_slug="two", **code)
        who = admin
        req("POST", path+"/problems", problem_id=q.id, label="B")
        req("PATCH", path, hide_problems=False)
        who = a
        sid = req("POST", "submissions", 202, problem_slug="one", **code)["id"]
        assert req("GET", "submissions?contest_slug=demo")[0]["id"] == sid
        req("GET", f"submissions/{sid}")
        who = b
        req("GET", "problems/one")
        req("GET", f"submissions/{sid}", 404)
        assert not req("GET", "submissions")
        who = admin
        req("GET", f"submissions/{sid}")
        req("PATCH", path, hide_problems=True)
        with SessionLocal() as db:
            s = db.get(Submission, sid)
            assert s.contest_id == cid
            s.created_at, s.verdict = start + timedelta(minutes=2), "WA"
            for u, prob, minutes, verdict, score in [(a,p,10,"AC",100),(a,p,11,"WA",20),(b,p,30,"AC",100),
                                                     (d,p,40,"AC",100),(d,q,75,"AC",100)]:
                db.add(Submission(user_id=u.id, problem_id=prob.id, contest_id=cid, language="python3",
                                  attempt_no={10: 2, 11: 3}.get(minutes, 1), verdict=verdict, score=score, created_at=start+timedelta(minutes=minutes),
                                  code=SubmissionCode(code_gz=gzip.compress(b"print(1)"))))
            db.commit()
        assert req("GET", board)["rows"][0]["username"] == "dung"
        who = b
        frozen = req("GET", board)
        assert frozen["frozen"]
        assert [(p["accepted"], p["first_seconds"]) for p in frozen["problems"]] == [(3, 600), (0, None)]
        found = req("GET", board + "?q=BOB")["rows"]
        assert len(found) == 1 and found[0]["username"] == "bob" and found[0]["rank"] == 1
        assert [(r["rank"], r["penalty"]) for r in frozen["rows"]] == [(1,30),(1,30),(3,40)], frozen
        assert frozen["rows"][2]["cells"][str(q.id)]["pending"] == 1
        req("POST", path+"/unfreeze", 403)
        who = admin
        req("PATCH", path, end_at=at(85))
        who = b
        assert req("GET", board)["frozen"]
        req("GET", "problems/one")
        req("GET", f"submissions/{sid}")
        req("POST", "submissions", 403, problem_slug="one", **code)
        who = admin
        with SessionLocal() as db:
            from sqlalchemy import select
            for row in db.scalars(select(Submission).where(Submission.problem_id == p.id, Submission.verdict=="AC")):
                row.code.code_gz = gzip.compress(("x = 1 + 2\n" * 12).encode())
            db.commit()
        scan = req("GET", path+"/similarity/"+str(p.id))
        assert scan["compared"] == 3 and scan["matches"] == 3, scan
        req("POST", path+"/unfreeze")
        who = b
        assert [r["rank"] for r in req("GET", board)["rows"]] == [1,2,2]
        who = admin
        req("PATCH", path, rule="ioi")
        assert [r["score"] for r in req("GET", board)["rows"]] == [200,100,100]
        assert req("POST", path+"/rejudge")["queued_count"] == 6
        assert all(r["score"] == 0 for r in req("GET", board)["rows"])
        job = req("POST", "internal/jobs/claim")
        req("POST", f"internal/jobs/{job['job_id']}/result", attempt=job["attempt"], verdict="AC", score=100, results=[dict(test_idx=1, verdict="AC")])
        assert req("GET", board)["rows"][0]["score"] == 100
        who = b
        practice = req("POST", "submissions", 202, problem_slug="one", language="python3", code="print(2)")
        assert req("GET", "submissions/"+str(practice["id"]))["contest_slug"] is None
        who = d
        v = path + "/virtual"
        body = dict(problem_slug="one", language="python3", code="print(2)", virtual_slug="demo")
        req("POST", "submissions", 403, **body)
        first = req("POST", v)
        assert req("POST", v) == first and len(req("GET", v)["tasks"]) == 2
        req("POST", "submissions", 422, contest_slug="demo", **body)
        vid = req("POST", "submissions", 202, **body)["id"]
        assert req("GET", f"submissions/{vid}")["virtual_slug"] == "demo"
        assert req("GET", v)["entries"][0]["id"] == vid
        assert all(row["id"] != vid for row in req("GET", "submissions?contest_slug=demo"))
        with SessionLocal() as db:
            row = db.get(Submission, vid)
            row.verdict, row.score, row.time_ms, row.memory_kb = "AC", 100, 40, 3000
            peer = db.get(Submission, practice["id"])
            peer.verdict, peer.time_ms, peer.memory_kb = "AC", 60, 2000
            db.commit()
        assert req("GET", v)["rows"][0]["score"] == 100
        assert req("GET", f"submissions/{vid}/performance")["time"]["better"] == 100
        with SessionLocal() as db:
            db.get(m.VirtualSession, 1).end_at = utcnow() - timedelta(seconds=1)
            db.commit()
        req("POST", "submissions", 403, **body)
        who = b
        assert req("GET", v)["entries"] == []
        who = admin
        req("DELETE", path, 204)
        req("GET", path, 404)
    engine.dispose()
    print("PASS: registration, visibility, ICPC ties, freeze, IOI, rejudge, practice, delete")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        try:
            smoke(Path(folder))
        finally:
            if "app.database" in sys.modules:
                sys.modules["app.database"].engine.dispose()
