import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-at-least-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import worker


class FakeBackend:
    def __init__(self):
        self.progress_updates = []

    def testcase(self, digest):
        return {"input-1": b"1", "input-2": b"2", "output-1": b"ok", "output-2": b"ok"}[digest]

    def progress(self, _job_id, payload):
        self.progress_updates.append(payload)


class FakeSandbox:
    created = []

    def __init__(self, _docker_client, language, _memory_mb):
        self.language = language
        self.container = object()
        self.compiled = False
        self.restored = None
        type(self).created.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return None

    def upload(self, _entries):
        return None

    def compile(self):
        self.compiled = True
        return 0, b""

    def snapshot_workdir(self):
        return b"compiled-build-files"

    def restore_workdir(self, archive, case_input):
        self.restored = archive

    def execute_test(self, *_args, **_kwargs):
        assert _kwargs["expected_bytes"] == 2
        return 0, 1, False

    def read_case(self, expected_bytes):
        assert expected_bytes == 2
        return b"ok", b"0"


class SubmissionContainerIsolationTests(unittest.TestCase):
    def setUp(self):
        FakeSandbox.created = []

    def test_every_testcase_uses_a_fresh_container_with_compiled_files(self):
        job = {
            "attempt": 1,
            "language": "python3",
            "code": "print(input())",
            "problem": {"memory_limit_mb": 64, "time_limit_ms": 1000, "total_points": 100},
            "testcases": [
                {"idx": 1, "in_hash": "input-1", "out_hash": "output-1", "is_sample": False},
                {"idx": 2, "in_hash": "input-2", "out_hash": "output-2", "is_sample": True},
            ],
        }
        language = {"image": "python", "source": "Main.py", "compile": ["fake-compiler"], "run": ["python3", "Main.py"]}
        backend = FakeBackend()
        with patch.object(worker, "DockerSandbox", FakeSandbox), patch.object(
            worker, "read_container_file", side_effect=lambda _container, path, **_kwargs:
                b"0" if path.endswith("run.memory") else
                b"private stderr" if path.endswith("case.err") else
                b"ok" if path.endswith("case.actual") else b"",
        ):
            worker.run_job(job, backend, 1, object(), {"python3": language})

        self.assertEqual(len(FakeSandbox.created), 3)
        self.assertTrue(FakeSandbox.created[0].compiled)
        self.assertEqual([sandbox.restored for sandbox in FakeSandbox.created[1:]],
                         [b"compiled-build-files", b"compiled-build-files"])
        results = [update["test_result"] for update in backend.progress_updates if "test_result" in update]
        self.assertEqual([item["log"] for item in results], ["", "private stderr"])


if __name__ == "__main__":
    unittest.main()
