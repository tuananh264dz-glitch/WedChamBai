import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import store_test_result


class FakeDB:
    def __init__(self):
        self.row = None

    def scalar(self, _query):
        return None

    def add(self, row):
        self.row = row


def result_item(verdict, log):
    return SimpleNamespace(test_idx=1, verdict=verdict, time_ms=1, memory_kb=1, log=log,
                           sample_input=None, sample_expected=None, sample_actual=None, sample_truncated=False)


class SubmissionLogStorageTests(unittest.TestCase):
    def test_hidden_runtime_log_is_not_persisted(self):
        db = FakeDB()

        store_test_result(db, 1, result_item("RE", "hidden test data"), is_sample=False)

        self.assertEqual(db.row.log, "")

    def test_sample_log_is_persisted(self):
        db = FakeDB()

        store_test_result(db, 1, result_item("RE", "sample runtime detail"), is_sample=True)

        self.assertEqual(db.row.log, "sample runtime detail")

    def test_compile_error_log_is_persisted_for_hidden_test(self):
        db = FakeDB()

        store_test_result(db, 1, result_item("CE", "compiler diagnostic"), is_sample=False)

        self.assertEqual(db.row.log, "compiler diagnostic")


if __name__ == "__main__":
    unittest.main()
