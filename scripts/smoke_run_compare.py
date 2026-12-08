"""Chạy từ thư mục gốc với Docker và image wedchambai-judge đã có."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))


def smoke(tmp):
    os.environ.update(DATABASE_URL=f"sqlite:///{tmp.as_posix()}/test.db", STORAGE_DIR=str(tmp / "objects"),
                      AUTH_SECRET="test-only-auth-secret-with-32-characters", JUDGE_SECRET="test-only-judge-secret-with-32-characters",
                      ADMIN_EMAIL="admin@example.org")
    from app import main as m
    from app.database import Base, SessionLocal, engine
    from app.routers.runs import RunRequest, utcnow
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        owner, other, admin = [m.User(username=n, display_name=n, email=n+"@example.org",
                                     email_verified_at=utcnow()) for n in ("owner1", "other", "admin")]
        db.add_all([owner, other, admin])
        db.commit()
    who = owner
    m.app.dependency_overrides[m.current_user] = lambda: who
    headers = {"Authorization": "Bearer " + os.environ["JUDGE_SECRET"]}
    data = {"language": "python3", "code": "print(sum(map(int,input().split())))", "input": "19 23\n"}
    with TestClient(m.app) as c:
        assert c.post("/api/run", json={**data, "input": "á"*32769}).status_code == 413
        assert c.post("/api/run", json={**data, "code": "x"*65537}).status_code == 413
        r = c.post("/api/run", json=data)
        assert r.status_code == 202, r.text
        url = "/api/run/" + str(r.json()["id"])
        assert c.post("/api/run", json=data).status_code == 429
        for who in (other, admin):
            assert c.get(url).status_code == 404
        who = owner
        assert c.get(url).json()["status"] == "QUEUED"
        job = c.post("/api/internal/jobs/claim", headers=headers).json()
        assert job["job_type"] == "run" and c.get(url).json()["status"] == "RUNNING"
        proc = subprocess.run(["docker", "run", "--rm", "-i", "--network", "none",
            "-v", "/var/run/docker.sock:/var/run/docker.sock", "-v", f"{root / 'judge/app'}:/app/app:ro",
            "-e", "JUDGE_SECRET", "-e", "LANGUAGES_FILE=/app/languages.yml", "--entrypoint", "python",
            "wedchambai-judge", "-c", "from app.worker import run_custom, load_languages; import docker,sys,json; "
            "print(json.dumps(run_custom(json.load(sys.stdin),docker.from_env(),load_languages())))"],
            input=json.dumps(job), capture_output=True, text=True, timeout=90)
        assert not proc.returncode, proc.stderr
        result = json.loads(proc.stdout)
        path = f"/api/internal/jobs/{job['job_id']}/run-result"
        assert c.post(path, json=result).status_code in (401, 403)
        assert c.post(path, json=result, headers=headers).status_code == 200
        out = c.get(url).json()
        assert (out["status"], out["verdict"], out["stdout"]) == ("DONE", "OK", "42\n"), out
        assert c.post(path, json=result, headers=headers).status_code == 409
        with SessionLocal() as db:
            for model in (m.Submission, m.DailyStat):
                assert db.scalar(select(func.count()).select_from(model)) == 0
            db.get(RunRequest, out["id"]).created_at = utcnow() - timedelta(hours=25)
            db.commit()
        who = other
        assert c.post("/api/run", json=data).status_code == 202
        who = owner
        assert c.get(url).status_code == 404
    engine.dispose()
    print("PASS: 19 + 23 = 42, 429, owner-only, secret, no submissions/stats, expiry")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        smoke(Path(folder))
