from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models import User, utcnow
from app.routers import profile_extra
from app.security import create_access_token


def test_admin_presence(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([User(username="admin", email="admin@example.org", email_verified_at=utcnow()),
                    User(username="alice")])
        db.commit()

    def session():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    monkeypatch.setitem(main.app.dependency_overrides, get_db, session)
    monkeypatch.setattr(main.get_settings(), "admin_email", "admin@example.org")
    monkeypatch.setattr(profile_extra, "_active", {})
    tick = 100
    monkeypatch.setattr(profile_extra, "monotonic", lambda: tick)
    client = TestClient(main.app)
    member = {"Authorization": "Bearer " + create_access_token("alice")}
    admin = {"Authorization": "Bearer " + create_access_token("admin")}
    url = "/api/admin/presence"

    def alice():
        response = client.get(url, headers=admin)
        assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
        rows = response.json()
        assert len(rows) == 2
        return next(row for row in rows if row["username"] == "alice")

    assert client.get(url).status_code == 401
    assert client.post("/api/presence").status_code == 401
    assert client.get(url, headers=member).status_code == 403
    assert not alice()["online"]
    for _ in range(2):
        assert client.post("/api/presence", headers=member).status_code == 204
    assert alice()["online"] and alice()["last_active_at"]
    tick += 89
    assert client.get("/api/auth/me", headers=member).status_code == 200
    assert alice()["online"]
    tick += 1
    assert not alice()["online"]
    assert client.post("/api/presence", headers=member).status_code == 204
    assert alice()["online"]
    assert client.post("/api/auth/logout", headers=member).status_code == 204
    assert not alice()["online"]
    assert client.post("/api/presence", headers=member).status_code == 401
    client.close()
    engine.dispose()
