import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import profile_payload
from app.models import Problem, Submission, User


class PersonalProblemPointsTests(unittest.TestCase):
    def test_later_solver_gets_points_even_when_not_first_ac(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db:
                owner = User(username="owner")
                later_solver = User(username="later")
                db.add_all([owner, later_solver])
                db.flush()
                problem = Problem(slug="p", title="Problem", owner_id=owner.id,
                                  visibility="public", total_points=100)
                db.add(problem)
                db.flush()
                db.add_all([
                    Submission(problem_id=problem.id, user_id=owner.id, language="cpp17",
                               verdict="AC", score=100, is_first_ac=True),
                    Submission(problem_id=problem.id, user_id=later_solver.id, language="python3",
                               verdict="AC", score=100, is_first_ac=False),
                ])
                db.commit()

                profile = profile_payload(later_solver, db)

                self.assertEqual(profile["total_points"], 100)
                self.assertEqual(profile["rank"], 1)
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
