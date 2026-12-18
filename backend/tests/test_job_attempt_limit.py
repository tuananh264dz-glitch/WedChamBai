import os
import sys
import gzip
import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base
from app.models import Job, Problem, Submission, SubmissionCode, Testcase, User


class JobAttemptLimitTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.user = User(username="alice")
        self.db.add(self.user)
        self.db.flush()
        self.problem = Problem(slug="p", title="Problem", owner_id=self.user.id, visibility="public")
        self.db.add(self.problem)
        self.db.flush()
        self.db.add(Testcase(problem_id=self.problem.id, idx=1, in_hash="a" * 64, out_hash="b" * 64))
        self.db.flush()
        self.submission = Submission(problem_id=self.problem.id, user_id=self.user.id,
                                     language="python3", verdict="QUEUED")
        self.submission.code = SubmissionCode(code_gz=gzip.compress(b"print(1)"))
        self.db.add(self.submission)
        self.db.flush()
        self.job = Job(submission_id=self.submission.id, status="QUEUED")
        self.db.add(self.job)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def check_partial(self, weighted, rule=None):
        self.problem.weighted_scoring = weighted
        self.db.add(Testcase(problem_id=self.problem.id, idx=2, weight=3, in_hash="a"*64, out_hash="b"*64))
        if rule:
            now = datetime.now(timezone.utc)
            contest = main.contests.Contest(slug="trial", title="Trial", owner_id=self.user.id,
                                             start_at=now, end_at=now+timedelta(hours=1), rule=rule)
            self.db.add(contest)
            self.db.flush()
            self.submission.contest_id = contest.id
        self.db.commit()
        claim = main.claim_job(self.db)
        report = main.SubmissionReport(attempt=claim["attempt"], verdict="WA", score=0,
            results=[{"test_idx": 1, "verdict": "AC"}, {"test_idx": 2, "verdict": "WA"}])
        main.report_result(claim["job_id"], report, self.db)
        self.db.refresh(self.submission)
        self.assertEqual(self.submission.verdict, "WA")
        self.assertEqual(self.submission.score, 25 if weighted and rule != "icpc" else 0)
        self.assertIsNotNone(self.job.finished_at)

    def test_weighted_practice(self):
        self.check_partial(True)

    def test_default_practice(self):
        self.check_partial(False)

    def test_icpc_ignores_weights(self):
        self.check_partial(True, "icpc")

    def test_ioi_weights(self):
        self.check_partial(True, "ioi")

    def test_job_schema_tracks_attempt_count(self):
        self.assertTrue(hasattr(Job, "attempts"), "jobs table must persist retry attempts")

    def test_retries_three_times_then_sets_system_error_verdict(self):
        for attempt in range(1, 4):
            claimed = main.claim_job(self.db)
            self.assertEqual(claimed["job_id"], self.job.id)
            self.db.refresh(self.job)
            self.assertEqual(self.job.attempts, attempt)
            result = main.report_job_failure(self.job.id,
                main.FailureReport(attempt=attempt, error="temporary judge failure"), self.db)
            self.assertEqual(result["status"], "FAILED" if attempt == 3 else "RETRYING")
        self.db.refresh(self.job)
        self.db.refresh(self.submission)
        self.assertEqual(self.job.status, "FAILED")
        self.assertEqual(self.submission.verdict, "SE")
        self.assertEqual(self.submission.progress_phase, "DONE")

    def test_stale_third_attempt_is_closed_after_worker_crash(self):
        self.job.status = "RUNNING"
        self.job.attempts = 3
        self.job.locked_at = datetime.now(timezone.utc) - timedelta(minutes=6)
        self.db.commit()

        self.assertEqual(main.claim_job(self.db), {"job": None})

        self.db.refresh(self.job)
        self.db.refresh(self.submission)
        self.assertEqual(self.job.status, "FAILED")
        self.assertEqual(self.submission.verdict, "SE")

    def test_migration_preserves_jobs_and_initializes_attempt_count(self):
        migration_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0015_job_attempts.py"
        spec = importlib.util.spec_from_file_location("job_attempts_migration", migration_path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration_engine = create_engine("sqlite://", poolclass=StaticPool)
        try:
            with migration_engine.begin() as connection:
                connection.exec_driver_sql("CREATE TABLE jobs (id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
                connection.exec_driver_sql("INSERT INTO jobs (id, status) VALUES (1, 'QUEUED')")
                context = MigrationContext.configure(connection)
                with Operations.context(context):
                    migration.upgrade()
                self.assertEqual(connection.exec_driver_sql(
                    "SELECT status, attempts FROM jobs WHERE id=1").fetchone(), ("QUEUED", 0))
        finally:
            migration_engine.dispose()


if __name__ == "__main__":
    unittest.main()
