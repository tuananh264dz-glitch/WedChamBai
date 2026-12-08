import gzip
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

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app import main
from app.models import Problem, Submission, SubmissionCode, User


class ProblemSolutionAccessTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.owner = User(username="owner", display_name="Owner")
        self.viewer = User(username="viewer", display_name="Viewer")
        self.other = User(username="other", display_name="Other")
        self.admin = User(username="admin", display_name="Admin")
        self.db.add_all([self.owner, self.viewer, self.other, self.admin])
        self.db.flush()
        self.problem = Problem(slug="p", title="Problem", owner_id=self.owner.id,
                               visibility="public", total_points=100)
        self.db.add(self.problem)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def submission(self, user, verdict, time_ms=None, score=0, code="print('hello')"):
        item = Submission(problem_id=self.problem.id, user_id=user.id, language="python3",
                          verdict=verdict, time_ms=time_ms, score=score)
        item.code = SubmissionCode(code_gz=gzip.compress(code.encode()))
        self.db.add(item)
        self.db.commit()
        return item

    def test_me_endpoint_returns_attempt_summary_and_latest_submission(self):
        empty = main.read_problem_me("p", db=self.db, user=self.viewer)
        self.assertEqual(empty["status"], "none")
        self.assertEqual(empty["attempts"], 0)
        self.assertIsNone(empty["last_submission_id"])

        self.submission(self.viewer, "WA", score=40)
        attempted = main.read_problem_me("p", db=self.db, user=self.viewer)
        self.assertEqual(attempted["status"], "attempted")
        self.assertEqual(attempted["attempts"], 1)
        latest = self.submission(self.viewer, "AC", time_ms=80, score=75)
        result = main.read_problem_me("p", db=self.db, user=self.viewer)
        self.assertEqual(result, {
            "username": "viewer", "display_name": "Viewer", "status": "accepted",
            "attempts": 2, "best_score": 75, "total_points": 100,
            "last_verdict": "AC", "last_submission_id": latest.id,
        })

    def test_solutions_require_ac_and_return_one_fastest_other_user_row(self):
        with self.assertRaises(HTTPException) as error:
            main.list_accepted_solutions("p", db=self.db, user=self.viewer)
        self.assertEqual(error.exception.status_code, 403)

        self.submission(self.viewer, "AC", time_ms=10)
        owner_fast = self.submission(self.owner, "AC", time_ms=80)
        self.submission(self.other, "AC", time_ms=120)
        fastest = self.submission(self.other, "AC", time_ms=40)
        self.submission(self.other, "WA", time_ms=1)
        with patch.object(main, "is_admin", side_effect=lambda user: user.id == self.admin.id):
            rows = main.list_accepted_solutions("p", db=self.db, user=self.viewer)

        self.assertEqual([row["submission_id"] for row in rows], [fastest.id, owner_fast.id])
        self.assertEqual([row["username"] for row in rows], ["other", "owner"])
        self.assertEqual(len({row["username"] for row in rows}), len(rows))

    def test_solutions_return_404_when_problem_is_not_visible(self):
        self.problem.visibility = "private"
        self.db.commit()
        with self.assertRaises(HTTPException) as error:
            main.list_accepted_solutions("p", db=self.db, user=self.viewer)
        self.assertEqual(error.exception.status_code, 404)

    def test_ac_on_another_problem_does_not_unlock_source(self):
        other_problem = Problem(slug="q", title="Other problem", owner_id=self.owner.id,
                                visibility="public")
        self.db.add(other_problem)
        self.db.flush()
        self.submission(self.viewer, "AC", time_ms=60)
        foreign = Submission(problem_id=other_problem.id, user_id=self.other.id, language="python3",
                             verdict="AC", time_ms=30)
        foreign.code = SubmissionCode(code_gz=gzip.compress(b"print('other problem')"))
        self.db.add(foreign)
        self.db.commit()
        with self.assertRaises(HTTPException) as error:
            main.read_submission(foreign.id, include_code=True, db=self.db, user=self.viewer)
        self.assertEqual(error.exception.status_code, 403)

    def test_solutions_are_capped_at_fifty_and_admin_can_view_without_ac(self):
        for number in range(52):
            solver = User(username=f"solver{number}", display_name=f"Solver {number}")
            self.db.add(solver)
            self.db.flush()
            self.submission(solver, "AC", time_ms=number + 1)
        with patch.object(main, "is_admin", side_effect=lambda user: user.id == self.admin.id):
            rows = main.list_accepted_solutions("p", db=self.db, user=self.admin)
        self.assertEqual(len(rows), 50)
        self.assertEqual(rows[0]["time_ms"], 1)

    def test_code_access_requires_viewer_ac_and_target_submission_ac(self):
        accepted = self.submission(self.other, "AC", time_ms=40, code="print('accepted')")
        rejected = self.submission(self.other, "WA", time_ms=50, code="print('private')")
        with self.assertRaises(HTTPException) as error:
            main.read_submission(accepted.id, include_code=True, db=self.db, user=self.viewer)
        self.assertEqual(error.exception.status_code, 403)

        self.submission(self.viewer, "AC", time_ms=60)
        visible = main.read_submission(accepted.id, include_code=True, db=self.db, user=self.viewer)
        self.assertEqual(visible["code"], "print('accepted')")
        with self.assertRaises(HTTPException) as error:
            main.read_submission(rejected.id, include_code=True, db=self.db, user=self.viewer)
        self.assertEqual(error.exception.status_code, 403)

    def test_code_owner_and_admin_access_remain_available(self):
        own = self.submission(self.viewer, "WA", code="print('mine')")
        self.assertEqual(main.read_submission(own.id, include_code=True, db=self.db,
                                              user=self.viewer)["code"], "print('mine')")
        accepted = self.submission(self.other, "AC", time_ms=40)
        with patch.object(main, "is_admin", side_effect=lambda user: user.id == self.admin.id):
            self.assertIn("code", main.read_submission(accepted.id, include_code=True,
                                                       db=self.db, user=self.admin))


if __name__ == "__main__":
    unittest.main()
