import gzip
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import main


def test_reclaimed_job_rejects_stale_worker():
    engine = create_engine("sqlite://")
    main.Job.metadata.create_all(engine)
    with Session(engine) as db:
        problem = main.Problem(slug="sum", title="Sum")
        user = main.User(username="worker-test")
        db.add_all([problem, user])
        db.flush()
        submission = main.Submission(problem_id=problem.id, user_id=user.id, language="cpp17",
                                     code=main.SubmissionCode(code_gz=gzip.compress(b"int main(){}")))
        db.add(submission)
        db.flush()
        db.add(main.Job(submission_id=submission.id, status="RUNNING", attempts=1,
                        locked_at=datetime.now(timezone.utc) - timedelta(minutes=6)))
        db.commit()
        claim = main.claim_job(db)
        assert claim["attempt"] == 2
        for report in (main.heartbeat_job, main.report_progress, main.report_result,
                       main.report_job_failure, main.report_generation_result):
            with pytest.raises(HTTPException) as exc:
                report(claim["job_id"], main.JobAttempt(attempt=1), db)
            assert exc.value.status_code == 409
            db.rollback()
        main.heartbeat_job(claim["job_id"], main.JobAttempt(attempt=2), db)

def test_queue_priority_and_eta_order():
    engine = create_engine("sqlite://")
    main.Job.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        db.add_all([main.User(id=i, username=f"user{i}") for i in range(1, 5)])
        db.add(main.Problem(id=1, slug="sum", title="Sum"))
        db.add(main.contests.Contest(id=1, owner_id=1, title="Test", slug="trial", rule="ioi",
                                    start_at=now-timedelta(hours=1), end_at=now+timedelta(hours=1)))
        for i, user_id in enumerate([1, 1, 2, 3, 4], 1):
            db.add(main.Submission(id=i, user_id=user_id, problem_id=1, language="python3",
                                   contest_id=1 if i == 4 else None))
            db.add(main.Job(id=i, submission_id=i, status="RUNNING" if i == 1 else "QUEUED",
                            created_at=now-timedelta(seconds=90 if i == 5 else 0)))
        db.commit()
        for index, submission in enumerate([5, 4, 3, 2]):
            assert main.judge_live.queue_stats(db, submission)["ahead"] == index

def test_idle_judge_does_not_request_sqlite_write_lock():
    from sqlalchemy import event

    engine = create_engine("sqlite://")
    main.Job.metadata.create_all(engine)
    statements = []

    @event.listens_for(engine, "before_cursor_execute")
    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    with Session(engine) as db:
        assert main.claim_job(db) == {"job": None}
        assert "BEGIN IMMEDIATE" not in statements


def test_rejected_submission_releases_sqlite_writer():
    engine = create_engine("sqlite://")
    main.Job.metadata.create_all(engine)
    with Session(engine) as db:
        with pytest.raises(HTTPException) as exc:
            main.create_submission(main.SubmissionCreate(
                problem_slug="missing", language="cpp17", code="int main(){}"),
                db, main.User(username="test"))
        assert exc.value.status_code == 404
        assert not db.in_transaction()
