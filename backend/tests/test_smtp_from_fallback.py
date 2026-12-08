import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import auth_service


class SmtpFromFallbackTests(unittest.TestCase):
    def test_empty_smtp_from_uses_gmail_user_as_sender(self):
        settings = SimpleNamespace(smtp_host="smtp.gmail.com", smtp_port=587,
                                   smtp_user="sender@gmail.com", smtp_password="app-password",
                                   smtp_from="", app_name="PandaCode")
        smtp_factory = unittest.mock.MagicMock()
        smtp = smtp_factory.return_value.__enter__.return_value
        with patch.object(auth_service, "get_settings", return_value=settings), \
             patch.object(auth_service.smtplib, "SMTP", smtp_factory):
            delivered = auth_service._send_code("person@example.com", "123456")

        self.assertTrue(delivered)
        message = smtp.send_message.call_args.args[0]
        self.assertEqual(message["From"], "sender@gmail.com")
        smtp.login.assert_called_once_with("sender@gmail.com", "app-password")


if __name__ == "__main__":
    unittest.main()
