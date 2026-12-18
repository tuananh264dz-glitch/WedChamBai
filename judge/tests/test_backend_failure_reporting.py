import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-at-least-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.worker import Backend


class FakeResponse:
    def __init__(self):
        self.checked = False

    def raise_for_status(self):
        self.checked = True


class FakeClient:
    def __init__(self):
        self.call = None
        self.response = FakeResponse()

    def post(self, path, json):
        self.call = (path, json)
        return self.response


class BackendFailureReportingTests(unittest.TestCase):
    def test_worker_reports_job_failure_to_backend(self):
        backend = Backend.__new__(Backend)
        backend.client = FakeClient()

        backend.fail(42, "sandbox failed", attempt=2)

        self.assertEqual(backend.client.call, ("/api/internal/jobs/42/failure", {"error": "sandbox failed", "attempt": 2}))
        self.assertTrue(backend.client.response.checked)


if __name__ == "__main__":
    unittest.main()
