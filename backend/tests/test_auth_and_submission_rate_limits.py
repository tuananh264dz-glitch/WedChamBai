import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException, Response
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import auth_service, main
from app.database import Base
from app.models import Job, Problem, Submission, Testcase, User
from app.schemas import LoginRequest, SubmissionCreate


def request_from(ip="198.51.100.20"):
    from starlette.requests import Request
    return Request({"type": "http", "method": "POST", "path": "/api/test",
                    "headers": [(b"x-real-ip", ip.encode())], "client": (ip, 12345),
                    "query_string": b""})


class AuthAndSubmissionRateLimitTests(unittest.TestCase):
    def setUp(self):
        with auth_service._lock:
            if hasattr(auth_service, "_rate_limits"):
                auth_service._rate_limits.clear()
            auth_service._pending.clear()
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.user = User(username="alice", email="alice@example.com", password_hash=None)
        self.db.add(self.user)
        self.db.flush()
        self.problem = Problem(slug="p", title="Problem", owner_id=self.user.id, visibility="public")
        self.db.add(self.problem)
        self.db.flush()
        self.db.add(Testcase(problem_id=self.problem.id, idx=1, in_hash="a" * 64, out_hash="b" * 64))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_repeated_failed_logins_are_rate_limited(self):
        for _ in range(10):
            with self.assertRaises(HTTPException) as error:
                main.login(LoginRequest(identifier="alice", password="bad"), Response(),
                           request_from(), self.db)
            self.assertEqual(error.exception.status_code, 401)
        with self.assertRaises(HTTPException) as error:
            main.login(LoginRequest(identifier="alice", password="bad"), Response(),
                       request_from(), self.db)
        self.assertEqual(error.exception.status_code, 429)

    def test_otp_send_is_rate_limited_per_account(self):
        with patch.object(auth_service, "_send_code", return_value=True):
            for _ in range(5):
                self.assertTrue(auth_service.start_email_verification(self.user.email, self.user))
                with auth_service._lock:
                    auth_service._pending.pop(self.user.email, None)
            with self.assertRaises(HTTPException) as error:
                auth_service.start_email_verification(self.user.email, self.user)
        self.assertEqual(error.exception.status_code, 429)

    def test_otp_confirmation_is_rate_limited_per_account(self):
        from datetime import datetime, timedelta, timezone
        for _ in range(10):
            with auth_service._lock:
                auth_service._pending[self.user.email] = {
                    "intent": "verify", "user_id": self.user.id,
                    "expires": datetime.now(timezone.utc) + timedelta(minutes=5),
                    "code_hash": "0" * 64, "tries": 0,
                }
            with self.assertRaises(HTTPException) as error:
                auth_service.confirm_email_verification(self.user.email, "111111", self.user, self.db)
            self.assertEqual(error.exception.status_code, 400)
        with self.assertRaises(HTTPException) as error:
            auth_service.confirm_email_verification(self.user.email, "111111", self.user, self.db)
        self.assertEqual(error.exception.status_code, 429)

    def test_per_user_queued_submission_limit(self):
        for _ in range(5):
            submission = Submission(problem_id=self.problem.id, user_id=self.user.id,
                                    language="python3", verdict="QUEUED")
            self.db.add(submission)
            self.db.flush()
            self.db.add(Job(submission_id=submission.id, status="QUEUED"))
        self.db.commit()
        with self.assertRaises(HTTPException) as error:
            main.create_submission(SubmissionCreate(problem_slug="p", language="python3", code="print(1)"),
                                  self.db, self.user)
        self.assertEqual(error.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()
