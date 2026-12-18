import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app import main
from app.models import Problem, Submission, User


class SqlPaginationAndVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.statements = []
        event.listen(self.engine, "before_cursor_execute", self.capture_sql)
        self.viewer = User(username="viewer")
        self.owner = User(username="owner")
        self.db.add_all([self.viewer, self.owner])
        self.db.flush()
        self.problems = []
        for index in range(3):
            problem = Problem(slug=f"public-{index}", title=f"Public {index}",
                               owner_id=self.owner.id, visibility="public")
            self.db.add(problem)
            self.db.flush()
            self.problems.append(problem)
            self.db.add(Submission(problem_id=problem.id, user_id=self.owner.id,
                                   language="python3", verdict="AC", score=100))
        private = Problem(slug="private", title="Private", owner_id=self.owner.id,
                          visibility="private")
        self.db.add(private)
        self.db.flush()
        self.private_problem = private
        self.db.add(Submission(problem_id=private.id, user_id=self.owner.id,
                               language="python3", verdict="AC", score=100))
        self.db.commit()
        self.statements.clear()

    def tearDown(self):
        event.remove(self.engine, "before_cursor_execute", self.capture_sql)
        self.db.close()
        self.engine.dispose()

    def capture_sql(self, _connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().lower().startswith("select"):
            self.statements.append(statement.lower())

    def test_problem_visibility_and_pagination_are_applied_in_sql(self):
        result = main.list_problems(page=1, limit=1, db=self.db, user=self.viewer)

        self.assertEqual(result["total"], 3)
        self.assertEqual(len(result["items"]), 1)
        self.assertNotEqual(result["items"][0]["slug"], "private")
        problem_queries = [sql for sql in self.statements if "from problems" in sql]
        self.assertTrue(any(" limit " in sql and " offset " in sql and "visibility" in sql
                            for sql in problem_queries), problem_queries)

    def test_numbered_titles_sort_before_pagination(self):
        for problem, title in zip(self.problems, ["Bài 10 A", "Bài 2. B", "Bài 1 C"]):
            problem.title = title
            problem.tags_json = '["ÔnThi"]'
        self.db.commit()

        def titles(page=1, **kwargs):
            result = main.list_problems(page=page, limit=2, tag="ÔnThi", db=self.db,
                                        user=self.viewer, **kwargs)
            return [item["title"] for item in result["items"]]

        self.assertEqual(titles(), ["Bài 1 C", "Bài 2. B"])
        self.assertEqual(titles(page=2), ["Bài 10 A"])
        self.assertEqual(titles(sort="title", order="desc"), ["Bài 10 A", "Bài 2. B"])
        self.assertEqual(titles(sort="slug"), ["Bài 10 A", "Bài 2. B"])

    def test_submissions_visibility_and_limit_are_applied_in_sql(self):
        self.statements.clear()

        rows = main.list_submissions(cursor=None, limit=1, day=None, db=self.db, user=self.viewer)

        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0]["problem_slug"], "private")
        submission_queries = [sql for sql in self.statements if "from submissions" in sql]
        self.assertTrue(any(" limit " in sql and "visibility" in sql
                            for sql in submission_queries), submission_queries)


if __name__ == "__main__":
    unittest.main()
