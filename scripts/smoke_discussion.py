"""Chạy từ thư mục dự án bằng Python của backend, chỉ dùng SQLite tạm."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))


def smoke(tmp):
    os.environ.update(DATABASE_URL=f"sqlite:///{tmp.as_posix()}/discussion.db", STORAGE_DIR=str(tmp / "objects"),
                      AUTH_SECRET="test-only-auth-secret-with-32-characters", JUDGE_SECRET="test-only-judge-secret-with-32-characters",
                      ADMIN_EMAIL="admin@example.org")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from app import main as m
    from app.database import SessionLocal, engine
    from app.discussion_models import Comment
    from app.models import utcnow

    with SessionLocal() as db:
        owner, other, admin = [m.User(username=n, display_name=n, email=n+"@example.org",
                                      email_verified_at=utcnow()) for n in ("writer", "other", "admin")]
        db.add_all([owner, other, admin])
        db.flush()
        problem = m.Problem(slug="hidden", title="Hidden", owner_id=owner.id, visibility="private", total_points=100)
        db.add(problem)
        db.commit()
    who = owner
    m.app.dependency_overrides[m.current_user] = lambda: who
    with TestClient(m.app) as client, patch("app.ratelimit.monotonic", return_value=1000) as clock:
        def req(method, path, status=200, **data):
            response = client.request(method, "/api/" + path, json=data or None)
            assert response.status_code == status, (method, path, response.status_code, response.text[:160])
            return response.json() if status != 204 else None

        def comment(kind, target_id, parent=None, body="Trả lời", status=201):
            clock.return_value += 6
            return req("POST", "comments", status, target_type=kind, target_id=target_id,
                       parent_id=parent, body_md=body, is_spoiler=False)

        private = f"comments?target_type=problem&target_id={problem.id}"
        first = comment("problem", problem.id, body="```py\nprint(1)\n```")
        assert first["is_spoiler"]
        req("POST", "comments", 429, target_type="problem", target_id=problem.id, body_md="spam")
        who = other
        req("GET", private, 404)
        comment("problem", problem.id, status=404)
        who = owner
        post = req("POST", "blogs", 201, title="Bài thử", body_md="Nội dung", tags=["DP"])["id"]
        path = f"blogs/{post}"
        thread = f"comments?target_type=blog&target_id={post}"
        comment("blog", post, first["id"], status=404)
        root = comment("blog", post)
        parent = root["id"]
        for _ in range(3):
            parent = comment("blog", post, parent)["id"]
        who = other
        assert not req("GET", "blogs?author=writer")["items"]
        req("GET", path, 404)
        req("GET", thread, 404)
        req("POST", path+"/vote", 404, value=1)
        req("PATCH", f"comments/{root['id']}", 404, body_md="x")
        who = admin
        assert req("GET", path)["can_edit"]
        req("PATCH", path, published=True)
        who = other
        req("PATCH", path, 403, title="Sai")
        req("DELETE", path, 403)
        req("DELETE", f"comments/{root['id']}", 403)
        for value, score in [(1, 1), (1, 0), (-1, -1), (1, 1)]:
            assert req("POST", path+"/vote", value=value)["score"] == score
        assert req("GET", "blogs?sort=top&author=writer")["items"][0]["score"] == 1
        who = owner
        leaf = f"comments/{parent}"
        assert req("PATCH", leaf, body_md="```code```", is_spoiler=False)["is_spoiler"]
        with SessionLocal() as db:
            db.get(Comment, parent).created_at = utcnow() - timedelta(minutes=16)
            db.commit()
        req("PATCH", leaf, 403, body_md="Quá hạn")
        req("DELETE", f"comments/{root['id']}", 204)
        rows = req("GET", thread)["items"]
        assert len(rows) == 4 and rows[0]["body_md"] == "[đã xóa]"
        assert all(b["parent_id"] == a["id"] for a, b in zip(rows, rows[1:]))
        for _ in range(20):
            comment("blog", post)
        page = req("GET", thread)
        assert len(page["items"]) == 20 and len(req("GET", thread+"&cursor="+str(page["next_cursor"]))["items"]) == 4
        comment("blog", post, body="x"*10001, status=422)
        req("PATCH", path, 422, body_md="x"*100001)
        req("PATCH", path, published=False)
        who = other
        req("GET", thread, 404)
        who = admin
        req("PATCH", leaf, body_md="Quản trị")
        req("DELETE", path, 204)
        req("GET", thread, 404)
        assert len(req("GET", private)["items"]) == 1
    engine.dispose()
    print("PASS: permissions, draft, nesting, pagination, soft delete, spoiler, edit window, limits, votes")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        smoke(Path(folder))
