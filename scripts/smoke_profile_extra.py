"""Kiểm tra hồ sơ trên SQLite tạm, dùng dependency current_user thật."""
from datetime import timedelta
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))


def smoke(tmp):
    os.environ.update(DATABASE_URL=f"sqlite:///{tmp.as_posix()}/profile.db", STORAGE_DIR=str(tmp / "objects"),
                      AUTH_SECRET="test-only-auth-secret-with-32-characters", JUDGE_SECRET="test-only-judge-secret-with-32-characters",
                      ADMIN_EMAIL="admin@example.org")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from app import main as m
    from app.database import SessionLocal, engine
    from app.models import utcnow, RatingHistory
    from app.routers import profile_extra
    from app.discussion_models import BlogPost, Comment

    now = utcnow()
    with SessionLocal() as db:
        a, b, admin = [m.User(username=n, display_name=n, email=n+"@example.org", email_verified_at=now)
                       for n in ("alice", "bob", "admin")]
        db.add_all([a,b,admin])
        db.flush()
        for i in range(11):
            p = m.Problem(slug=f"p{i}", title=f"Bài {i}", owner_id=a.id, total_points=100,
                          visibility="private" if i == 9 else "public",
                          available_from=now+timedelta(days=1) if i == 10 else None,
                          tags_json='["secret"]' if i >= 9 else '["DP","DP"]')
            db.add(p)
            db.flush()
            if i < 9:
                db.add(m.Submission(user_id=b.id, problem_id=p.id, language="python3", verdict="AC"))
            db.add(m.Submission(user_id=a.id, problem_id=p.id, language="python3", verdict="AC"))
        db.add(m.Submission(user_id=a.id, problem_id=p.id, language="python3", verdict="AC", attempt_no=2))
        db.add_all([BlogPost(author_id=a.id, title="Bài", body_md="A", published=True, score=7),
                    BlogPost(author_id=a.id, title="Nháp", body_md="B", published=False, score=3),
                    Comment(user_id=a.id, target_type="problem", target_id=p.id, body_md="Chào"),
                    Comment(user_id=a.id, target_type="problem", target_id=p.id, body_md="Ẩn", deleted=True)])
        db.add_all([RatingHistory(user_id=a.id, rating=r, contest_name="Cũ", created_at=now+timedelta(seconds=i))
                    for i,r in enumerate((1250,1300))])
        db.commit()

    writes = []
    @event.listens_for(engine, "before_cursor_execute")
    def capture(_conn, _cursor, sql, *_):
        if sql.lower().startswith("update users set last_active_at"):
            writes.append(sql)

    who = b
    m.app.dependency_overrides[m.require_user] = lambda: (who.username, who.token_version)
    with TestClient(m.app) as client:
        def req(method, url, status=200, **data):
            r = client.request(method, "/api/"+url, json=data or None)
            assert r.status_code == status, (method, url, r.status_code, r.text[:200])
            return r.json()

        me = req("GET", "profile")
        assert me["last_active_at"] and me["country"] is None and me["rating"] is None and not me["rating_history"]
        assert next(badge for badge in me["badges"] if badge["id"] == "solved-10")["progress"] == 0.9
        public = req("GET", "users/alice/profile")
        assert not public.get("email") and public["contribution"] == {"blogs":1, "comments":1, "blog_score":7}
        assert public["rating_history"][-1]["delta"] == 50
        solved = req("GET", "profile/alice/solved")
        assert solved["tag_totals"] == {"DP":9} and len(solved["items"]) == 9
        assert all("code" not in item and item["slug"] not in ("p9","p10") for item in solved["items"])
        req("POST", "users/bob/follow", 400)
        for _ in range(2):
            assert req("POST", "users/alice/follow")["followers_count"] == 1
        assert req("GET", "users/alice/profile")["is_following"]
        assert req("GET", "users/alice/followers")["items"][0]["username"] == "bob"
        assert req("GET", "users/bob/following")["items"][0]["rating"] == 1300
        for _ in range(2):
            assert req("DELETE", "users/alice/follow")["followers_count"] == 0
        fields = dict(display_name="Bob", email=b.email, bio="Chào")
        req("PATCH", "settings/profile", 422, **fields, country="ZZ")
        req("PATCH", "settings/profile", 422, **fields, organization="x"*121)
        req("PATCH", "settings/profile", **fields, country="VN", school="  A  ", organization=" B ")
        saved = req("GET", "profile")
        assert (saved["country"], saved["school"], saved["organization"]) == ("VN","A","B")
        assert len(writes) == 1, len(writes)
        with patch.object(profile_extra, "monotonic", return_value=profile_extra.monotonic()+305), patch.object(
                profile_extra, "utcnow", return_value=now+timedelta(minutes=6)):
            req("GET", "profile")
            assert len(writes) == 2
        who = a
        assert len(req("GET", "profile/alice/solved")["items"]) == 11
        who = admin
        assert len(req("GET", "profile/alice/solved")["items"]) == 11
        print("PASS: last_active, badges, privacy, follow, profile fields, contributions, legacy delta, solved")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        try:
            smoke(Path(folder))
        finally:
            if "app.database" in sys.modules:
                sys.modules["app.database"].engine.dispose()
