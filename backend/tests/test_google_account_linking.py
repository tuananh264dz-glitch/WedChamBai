import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
os.environ.setdefault("GOOGLE_CLIENT_ID", "unit-test-google-client")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth_service import google_user, password_hash
from app.database import Base
from app.models import User


class GoogleAccountLinkingTests(unittest.TestCase):
    def test_unverified_password_account_is_locked_before_google_link(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        try:
            with Session(engine, expire_on_commit=False) as db:
                user = User(username="admin", display_name="Admin", email="admin@example.com",
                            password_hash=password_hash("old-password"), role="owner", token_version=0)
                db.add(user)
                db.commit()
                old_hash = user.password_hash
                claims = {"email": "admin@example.com", "email_verified": True, "name": "Admin"}
                with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
                    linked = google_user("signed-google-credential", db)

                self.assertIsNone(linked.password_hash)
                self.assertNotEqual(linked.password_hash, old_hash)
                self.assertEqual(linked.token_version, 1)
                self.assertIsNotNone(linked.email_verified_at)
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
