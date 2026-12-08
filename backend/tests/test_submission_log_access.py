import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.main import read_submission
from app.models import Problem, Submission, SubmissionResult, User


class SubmissionLogAccessTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        owner = User(username="owner", email="owner@example.com")
        viewer = User(username="viewer", email="viewer@example.com")
        admin = User(username="admin", email="admin@example.com",
                     email_verified_at=datetime.now(timezone.utc))
        self.db.add_all([owner, viewer, admin])
        self.db.flush()
        problem = Problem(slug="p", title="Problem", owner_id=owner.id, visibility="public")
        self.db.add(problem)
        self.db.flush()
        submission = Submission(problem_id=problem.id, user_id=owner.id, language="python3", verdict="RE")
        self.db.add(submission)
        self.db.flush()
        self.db.add(SubmissionResult(submission_id=submission.id, test_idx=1, verdict="RE",
                                     log="private runtime detail"))
        self.db.commit()
        self.submission_id = submission.id
        self.owner, self.viewer, self.admin = owner, viewer, admin

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def logs_for(self, user):
        return read_submission(self.submission_id, db=self.db, user=user)["results"][0]["log"]

    def test_logs_are_visible_to_owner_and_admin_only(self):
        self.assertEqual(self.logs_for(self.owner), "private runtime detail")
        self.assertEqual(self.logs_for(self.viewer), "")
        with patch("app.auth_service.get_settings", return_value=SimpleNamespace(admin_email="admin@example.com")):
            self.assertEqual(self.logs_for(self.admin), "private runtime detail")


if __name__ == "__main__":
    unittest.main()
