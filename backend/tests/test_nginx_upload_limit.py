import re
import unittest
from pathlib import Path


class NginxUploadLimitTests(unittest.TestCase):
    def test_nginx_allows_55_megabyte_requests(self):
        nginx_path = Path(__file__).resolve().parents[2] / "frontend" / "nginx.conf"
        config = nginx_path.read_text(encoding="utf-8")
        self.assertRegex(config, r"(?m)^\s*client_max_body_size\s+55m\s*;")


if __name__ == "__main__":
    unittest.main()
