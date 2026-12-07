import os
import sys
import importlib.util
import sqlite3
import unittest
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jwt
from fastapi import HTTPException
from fastapi.requests import Request
from fastapi.responses import Response
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app import auth_service, main
from app.auth_service import password_hash
from app.config import get_settings
from app.database import Base, get_db
from app.models import User
from app.schemas import LoginRequest, PasswordUpdate
from app.security import require_user


class SessionRevocationTests(unittest.TestCase):
    def setUp(self):
        with auth_service._lock:
            auth_service._rate_limits.clear()
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)

        def override_get_db():
            db = self.sessions()
            try:
                yield db
            finally:
                db.close()

        main.app.dependency_overrides[get_db] = override_get_db
        with self.sessions() as db:
            db.add(User(username="alice", display_name="Alice", email="alice@example.com",
                        password_hash=password_hash("old-password"), role="member"))
            db.commit()
        self.db = self.sessions()
        self.old_token = self.login("old-password")

    def tearDown(self):
        self.db.close()
        main.app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def login(self, password):
        response = Response()
        main.login(LoginRequest(identifier="alice", password=password), response,
                   self.request_for(""), self.db)
        return self.token_from_response(response)

    @staticmethod
    def token_from_response(response):
        cookie = response.headers["set-cookie"].split(";", 1)[0]
        return cookie.split("=", 1)[1]

    @staticmethod
    def request_for(token, path="/api/profile"):
        return Request({"type": "http", "method": "GET", "scheme": "http", "path": path,
                        "raw_path": path.encode(), "query_string": b"",
                        "headers": [(b"cookie", f"pandacode_session={token}".encode())],
                        "client": ("test", 1), "server": ("test", 80)})

    def authenticate(self, token):
        request = self.request_for(token)
        token_data = require_user(request, None)
        return main.current_user(request, self.db, token_data)

    def test_login_token_contains_current_token_version(self):
        claims = jwt.decode(self.old_token, get_settings().auth_secret, algorithms=["HS256"])
        self.assertEqual(claims.get("token_version"), 0)

    def test_logout_revokes_existing_token(self):
        response = Response()
        user = self.authenticate(self.old_token)
        main.auth_logout(response, self.db, user)

        with self.assertRaises(HTTPException) as error:
            self.authenticate(self.old_token)
        self.assertEqual(error.exception.status_code, 401)

    def test_password_change_revokes_old_token_and_returns_new_session(self):
        response = Response()
        user = self.authenticate(self.old_token)
        main.update_password(PasswordUpdate(current_password="old-password",
            new_password="new-password-123"), response, self.db, user)
        new_token = self.token_from_response(response)

        self.assertNotEqual(new_token, self.old_token)
        with self.assertRaises(HTTPException) as error:
            self.authenticate(self.old_token)
        self.assertEqual(error.exception.status_code, 401)
        self.authenticate(new_token)
        claims = jwt.decode(new_token, get_settings().auth_secret, algorithms=["HS256"])
        self.assertEqual(claims.get("token_version"), 1)

    def test_migration_preserves_users_and_initializes_versions(self):
        migration_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0014_user_token_version.py"
        spec = importlib.util.spec_from_file_location("user_token_version_migration", migration_path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration_engine = create_engine("sqlite://", poolclass=StaticPool)
        try:
            with migration_engine.begin() as connection:
                connection.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL)")
                connection.exec_driver_sql("INSERT INTO users (id, username) VALUES (1, 'alice')")
                context = MigrationContext.configure(connection)
                with Operations.context(context):
                    migration.upgrade()
                self.assertEqual(connection.exec_driver_sql(
                    "SELECT username, token_version FROM users WHERE id=1").fetchone(), ("alice", 0))
        finally:
            migration_engine.dispose()


if __name__ == "__main__":
    unittest.main()
