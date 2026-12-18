import os
import sys
import unittest
from unittest.mock import MagicMock
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-at-least-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.worker import DockerSandbox, bounded_container_file, read_container_file


class FakeContainer:
    def __init__(self, output=b"payload"):
        self.output = output
        self.commands = []

    def exec_run(self, command, **_kwargs):
        self.commands.append(command)
        return SimpleNamespace(exit_code=0, output=self.output)


class SafeContainerReadTests(unittest.TestCase):
    def assert_bounded_regular_file_command(self, command, bytes_to_read):
        shell = " ".join(command)
        self.assertIn("timeout", shell)
        self.assertIn("head -c", shell)
        self.assertIn(f"head -c {bytes_to_read}", shell)
        self.assertIn("test ! -L", shell)
        self.assertNotIn("/bin/cat", shell)
        self.assertNotIn("/usr/bin/stat", shell)

    def test_large_reference_output_budget(self):
        sandbox = DockerSandbox(None, {}, 256)
        sandbox.container = MagicMock()
        run = sandbox.container.exec_run
        run.return_value = SimpleNamespace(exit_code=0, output=(b"1 0", None))
        for size, blocks in [(0, 40960), (20 * 1024**2, 40960), (43545600, 95682)]:
            sandbox.execute_test(["./Main"], 5, "in", "out", "err", expected_bytes=size)
            self.assertIn(f"ulimit -f {blocks}\n", run.call_args.args[0][-1])

    def test_read_container_file_bounds_data_in_container(self):
        container = FakeContainer(b"x" * 100_000)

        content = read_container_file(container, "/tmp/work/case.err", limit=32)

        self.assertEqual(len(content), 32)
        self.assertEqual(len(container.commands), 1)
        self.assert_bounded_regular_file_command(container.commands[0], 32)

    def test_bounded_container_file_uses_same_safe_read(self):
        container = FakeContainer(b"payload")

        content = bounded_container_file(container, "/tmp/work/generated.json", limit=32)

        self.assertEqual(content, b"payload")
        self.assertEqual(len(container.commands), 1)
        self.assert_bounded_regular_file_command(container.commands[0], 33)

    def test_bounded_container_file_rejects_oversized_data(self):
        container = FakeContainer(b"x" * 33)

        with self.assertRaises(ValueError):
            bounded_container_file(container, "/tmp/work/generated.json", limit=32)


if __name__ == "__main__":
    unittest.main()
