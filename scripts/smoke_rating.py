"""Kiểm tra rating và xếp hạng trên SQLite tạm."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))


def smoke(tmp):
    os.environ.update(DATABASE_URL=f"sqlite:///{tmp.as_posix()}/rating.db", STORAGE_DIR=str(tmp / "objects"),
                      AUTH_SECRET="test-only-auth-secret-with-32-characters", JUDGE_SECRET="test-only-judge-secret-with-32-characters",
                      ADMIN_EMAIL="admin@example.org")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from app import main as m
    from app.database import SessionLocal
    from app.models import Contest, ContestProblem, Participant, RatingHistory, utcnow

    now = utcnow()
    today = now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    with SessionLocal() as db:
        admin, a, b, c, idle = [m.User(username=n, display_name=n, email=n+"@example.org", email_verified_at=now)
                                for n in ("admin", "alice", "bob", "chi", "idle")]
        db.add_all([admin, a, b, c, idle])
        db.flush()
        group = m.Group(name="Đội", owner_id=a.id)
        problem = m.Problem(slug="a", title="A", owner_id=admin.id, visibility="public", total_points=100)
        contest = Contest(slug="demo", title="Thi thử", rule="icpc", owner_id=admin.id,
                          start_at=now-timedelta(hours=2), end_at=now+timedelta(hours=1))
        db.add_all([group, problem, contest])
        db.flush()
        db.add_all([m.GroupMember(group_id=group.id, user_id=u.id) for u in (a, b)])
        db.add(ContestProblem(contest_id=contest.id, problem_id=problem.id, label="A", position=0))
        db.add_all([Participant(contest_id=contest.id, user_id=u.id) for u in (a,b,c,idle)])
        for u, minutes in [(a,10), (b,10), (c,40)]:
            db.add(m.Submission(contest_id=contest.id, problem_id=problem.id, user_id=u.id,
                language="python3", created_at=contest.start_at + timedelta(minutes=minutes), verdict="AC", score=100))
        db.add(m.Submission(problem_id=problem.id, user_id=a.id, language="python3", verdict="AC", score=50, attempt_no=2))
        db.add(RatingHistory(user_id=c.id, contest_name="Cũ", rating=1100, created_at=now-timedelta(days=10)))
        db.add(RatingHistory(user_id=c.id, contest_name="Cũ hơn", rating=2000, created_at=now-timedelta(days=30)))
        gains = [(today-timedelta(days=i), i+1) for i in range(35)]
        db.add_all([m.DailyStat(user_id=a.id, date=day, points_gained=value) for day, value in gains])
        db.commit()
    who = a
    m.app.dependency_overrides[m.current_user] = lambda: who
    with TestClient(m.app) as client:
        def get(path):
            r = client.get("/api/"+path)
            assert r.status_code == 200, (path, r.text[:200])
            return r.json()

        path = "/api/contests/demo/finalize"
        assert client.post(path).status_code == 403
        assert get("leaderboard?scope=rating")["items"][0]["rating"] == 1100
        who = admin
        assert client.post(path).status_code == 409
        with SessionLocal() as db:
            db.get(Contest, contest.id).end_at = now-timedelta(minutes=30)
            db.commit()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: client.post(path), range(2)))
        assert sorted(r.status_code for r in results) == [200,409], [r.text for r in results]
        assert client.post(path).status_code == 409
        with SessionLocal() as db:
            rows = db.scalars(select(RatingHistory).where(RatingHistory.contest_id == contest.id)).all()
            assert sorted(r.rank for r in rows) == [1.5,1.5,3]
            assert sum(r.delta for r in rows) == 0 and db.get(Contest, contest.id).finalized
            assert all(r.rating - r.delta == (1100 if r.user_id == c.id else 1200) for r in rows)
        who = a
        rating = get("leaderboard?scope=rating")
        assert rating["total"] == 3
        for who in (a,b,c):
            profile = get("profile")
            me = get("leaderboard?scope=rating&limit=1")["me"]
            assert me["rank"] == profile["rating_rank"] and me["value"] == profile["rating"]
            assert profile["rating_history"][-1]["contest_id"] == contest.id
        who = c
        assert get("leaderboard?scope=rating&limit=1")["me"]["username"] == "chi"
        who = idle
        assert get("leaderboard?scope=rating")["me"] is None
        who = a
        assert get("leaderboard?scope=points")["me"]["value"] == 100
        for scope, start in [("week", today-timedelta(days=today.weekday())), ("month", today.replace(day=1))]:
            assert get("leaderboard?scope="+scope)["me"]["value"] == sum(v for day,v in gains if day >= start)
        group_path = f"leaderboard?scope=points&group_id={group.id}"
        assert [row["rank"] for row in get(group_path)["items"]] == [1,1]
        assert get("groups")[0]["role"] == "member"
        who = admin
        assert get(group_path)["total"] == 2
        who = c
        assert client.get("/api/"+group_path).status_code == 403
        who = a
        with SessionLocal() as db:
            db.delete(db.get(m.GroupMember, (group.id,a.id)))
            db.commit()
        assert client.get("/api/"+group_path).status_code == 403
        print("PASS: concurrent 200/409, 3 rated, rank 1.5/1.5/3, delta sum 0, profile, week/month, groups, pagination")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        try:
            smoke(Path(folder))
        finally:
            if "app.database" in sys.modules:
                sys.modules["app.database"].engine.dispose()
