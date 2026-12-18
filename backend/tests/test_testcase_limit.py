import asyncio
import io
import json
import os
import sys
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Problem, User

from app import main
from app.schemas import TestcaseCreate as CaseInput


def build_archive(count: int, *, bulk: bool = False) -> bytes:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        if bulk:
            output.writestr("p/problem.json", json.dumps({"slug": "p", "title": "Problem"}))
            output.writestr("p/statement.md", "Statement")
        for index in range(1, count + 1):
            prefix = f"p/tests/{index}" if bulk else str(index)
            output.writestr(f"{prefix}.in", "input")
            output.writestr(f"{prefix}.out", "output")
    return archive.getvalue()


class TestcaseLimitTests(unittest.TestCase):
    def test_pdf_tests_saved_together_and_hidden_from_samples(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        draft, = main.validate_pdf_drafts([{"title": "Temperature", "testcases": [
            {"input": "24", "output": "75.20"}, {"input": "0", "output": "32.00"}]}])
        with Session(engine) as db, patch.object(main, "put_object", side_effect=lambda data: data.hex()):
            owner = User(username="admin")
            db.add(owner)
            db.commit()
            with patch.object(main, "MAX_TESTCASE_BYTES", 6), self.assertRaises(HTTPException):
                main.create_problem(draft, db, owner)
            self.assertEqual(db.query(Problem).count(), 0)
            result = main.create_problem(draft, db, owner)
            self.assertEqual(result["testcase_count"], 2)
            self.assertEqual(result["samples"], [])
            rows = main.list_testcases(draft.slug, db, owner)
            self.assertEqual([row["idx"] for row in rows], [1, 2])
            self.assertTrue(all(not row["is_sample"] for row in rows))
            with patch.object(main, "get_object", side_effect=bytes.fromhex):
                test = main.read_testcase(draft.slug, 1, db, owner)
                self.assertEqual((test["input"], test["output"]), ("24", "75.20"))

    def test_manual_add_rejects_testcase_over_limit(self):
        db = SimpleNamespace(scalar=lambda *_: 1, add=lambda *_: None, commit=lambda: None,
                             refresh=lambda *_: None)
        with (patch.object(main.settings, "max_testcases_per_problem", 1),
              patch.object(main, "get_problem_or_404", return_value=SimpleNamespace(id=1)),
              patch.object(main, "put_object", return_value="a" * 64)):
            with self.assertRaises(HTTPException) as error:
                main.create_testcase("p", CaseInput(input="i", output="o"), db, _owner=None)
        self.assertEqual(error.exception.status_code, 422)

    def test_replacement_zip_rejects_more_than_limit(self):
        archive = UploadFile(filename="tests.zip", file=io.BytesIO(build_archive(2)))
        with (patch.object(main.settings, "max_testcases_per_problem", 1),
              patch.object(main, "get_problem_or_404", return_value=SimpleNamespace(id=1))):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(main.upload_testcases("p", archive, db=SimpleNamespace(), _owner=None))
        self.assertEqual(error.exception.status_code, 422)

    def test_bulk_import_rejects_problem_over_limit(self):
        with patch.object(main.settings, "max_testcases_per_problem", 1):
            with self.assertRaises(HTTPException) as error:
                main.parse_problem_zip(build_archive(2, bulk=True))
        self.assertEqual(error.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
