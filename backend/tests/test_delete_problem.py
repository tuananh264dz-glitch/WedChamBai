from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.models import utcnow


def test_delete_solved_problem_and_preserve_other_results():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    now = utcnow()
    with sessions() as db:
        owner = main.User(username="admin", id=1)
        member = main.User(username="student", id=2)
        db.add_all([owner, member])
        db.flush()
        db.add(main.contests.Contest(id=1, owner_id=1, title="Contest", slug="demo",
            rule="icpc", start_at=now-timedelta(hours=2), end_at=now-timedelta(hours=1)))
        db.flush()
        for i in (1, 2):
            db.add(main.Problem(id=i, title=str(i), slug=f"p{i}", owner_id=1))
            db.flush()
            db.add(main.contests.CP(contest_id=1, problem_id=i, label=str(i), position=i))
            db.add(main.Testcase(problem_id=i, idx=1, in_hash="a", out_hash="b"))
            db.add(main.Submission(id=i, user_id=2, problem_id=i, contest_id=1, language="python3",
                verdict="AC", stats_recorded=True, stats_verdict="AC", created_at=now,
                score=100, points_delta=100, code=main.SubmissionCode(code_gz=b"code")))
            db.flush()
            db.add(main.SubmissionResult(submission_id=i, test_idx=1, verdict="AC"))
            db.add(main.Job(id=i, submission_id=i, status="DONE"))
        db.add(main.Submission(id=3, user_id=1, problem_id=1, language="python3", verdict="RUNNING"))
        db.flush()
        db.add(main.Job(id=3, submission_id=3, status="RUNNING", attempts=1))
        db.add(main.DailyStat(user_id=2, date=main.local_submission_date(now),
            submissions=2, accepted=2, points_gained=200, public_submissions=2,
            public_accepted=2, public_points_gained=200))
        db.add(main.Comment(target_id=1, target_type="problem", user_id=2, body_md="old"))
        db.add(main.Comment(target_id=1, target_type="blog", user_id=2, body_md="keep"))
        db.commit()

    def database():
        with sessions() as db:
            yield db

    old = main.app.dependency_overrides.copy()
    main.app.dependency_overrides[get_db] = database
    main.app.dependency_overrides[main.current_user] = lambda: member
    try:
        client = TestClient(main.app)
        url = "/api/problems/p1"
        assert client.delete(url).status_code == 403
        assert client.get(url+"/deletion-summary").status_code == 403
        main.app.dependency_overrides[main.require_admin] = lambda: owner
        info = client.get(url+"/deletion-summary").json()
        assert (info["total"], info["accepted"], info["contests"]) == (2, 1, 1)
        assert client.delete(url+"?expected_id=2").status_code == 409
        assert client.delete(url+"?expected_id=1").status_code == 204
        with sessions() as db:
            for model in (main.Problem, main.Submission, main.SubmissionResult, main.SubmissionCode, main.Testcase):
                assert len(db.scalars(select(model)).all()) == 1
            assert db.get(main.Problem, 2).slug == "p2"
            assert db.get(main.contests.CP, (1, 2))
            assert db.get(main.Job, 3).status == "FAILED"
            assert db.scalar(select(main.Comment)).body_md == "keep"
            stat = db.scalar(select(main.DailyStat))
            assert (stat.accepted, stat.submissions, stat.points_gained, stat.public_points_gained) == (1,1,100,100)
            assert not db.execute(text("PRAGMA foreign_key_check")).all()
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(old)
        engine.dispose()
