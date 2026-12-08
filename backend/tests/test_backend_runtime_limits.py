import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


class BackendRuntimeLimitTests(unittest.TestCase):
    def test_backend_image_drops_privileges_and_compose_limits_resources(self):
        dockerfile = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
        compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
        backend = compose["services"]["backend"]

        self.assertRegex(dockerfile, r"(?m)^USER\s+10001:10001\s*$")
        self.assertGreater(float(backend["cpus"]), 0)
        self.assertTrue(backend["mem_limit"])
        self.assertIn("data-init", backend["depends_on"])


if __name__ == "__main__":
    unittest.main()
