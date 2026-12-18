import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-at-least-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.worker import execute_timed_test


class NativeLimitTests(unittest.TestCase):
    def test_budget_and_hard_stop(self):
        for lang in ("c", "cpp17", "java", "python3", "csharp"):
            for ms in (500, 1000, 2000, 5000):
                with self.subTest(lang=lang, ms=ms):
                    native = lang in {"c", "cpp17"}
                    sandbox = Mock()
                    sandbox.execute_test.return_value = (0, 1000, False)
                    result = execute_timed_test(sandbox, lang, ["prog"], ms, "in", "out", "err")
                    sandbox.execute_test.assert_called_once_with(
                        ["prog"], 1 if native else ms / 1000, "in", "out", "err", hard_stop=native)
                    self.assertEqual(result, (0, 1000, False))

    def test_timeout_exit_codes(self):
        sandbox = Mock()
        for code, elapsed, oom, expected in [
            (0, 1001, False, 124), (137, 1000, False, 124),
            (137, 1004, True, 137), (137, 42, False, 137), (0, 999, False, 0)
        ]:
            sandbox.execute_test.return_value = (code, elapsed, oom)
            self.assertEqual(execute_timed_test(sandbox, "cpp17", [], 5000), (expected, elapsed, oom))
            self.assertEqual(execute_timed_test(sandbox, "python3", [], 5000), (code, elapsed, oom))
