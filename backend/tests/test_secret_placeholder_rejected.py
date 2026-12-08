import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import ValidationError

from app.config import Settings


class PlaceholderSecretTests(unittest.TestCase):
    def test_rejects_placeholder_auth_secret(self):
        with self.assertRaises(ValidationError):
            Settings(SECRET_KEY="replace-with-a-real-authentication-secret-value",
                     judge_secret="unit-test-judge-secret-with-more-than-32-characters",
                     _env_file=None)

    def test_rejects_placeholder_judge_secret(self):
        with self.assertRaises(ValidationError):
            Settings(SECRET_KEY="unit-test-secret-key-with-more-than-32-characters",
                     judge_secret="replace-with-a-real-judge-secret-value-123456",
                     _env_file=None)


if __name__ == "__main__":
    unittest.main()
