import unittest
from pathlib import Path

import yaml


class BackendPortBindingTests(unittest.TestCase):
    def test_backend_port_is_bound_to_loopback_only(self):
        compose_path = Path(__file__).resolve().parents[2] / "docker-compose.yml"
        compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
        self.assertEqual(compose["services"]["backend"]["ports"],
                         ["127.0.0.1:${API_PORT:-8000}:8000"])


if __name__ == "__main__":
    unittest.main()
