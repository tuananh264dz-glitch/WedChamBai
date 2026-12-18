import os
from pathlib import Path


BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")
JUDGE_SECRET = os.environ["JUDGE_SECRET"]
CACHE_DIR = Path(os.getenv("JUDGE_CACHE_DIR", "/var/cache/judge"))
LANGUAGES_FILE = Path(os.getenv("LANGUAGES_FILE", "/app/languages.yml"))
POLL_INTERVAL_SECONDS = float(os.getenv("POLL_INTERVAL_SECONDS", "2"))
HEARTBEAT_INTERVAL_SECONDS = float(os.getenv("HEARTBEAT_INTERVAL_SECONDS", "90"))
COMPILE_TIMEOUT_SECONDS = int(os.getenv("COMPILE_TIMEOUT_SECONDS", "30"))
MAX_TESTCASE_BYTES = int(os.getenv("MAX_TESTCASE_BYTES", str(50 * 1024 * 1024)))
REPLICAS = max(1, int(os.getenv("JUDGE_REPLICAS", "1")))
TEST_WORKERS = max(1, int(os.getenv("JUDGE_TEST_WORKERS", "3")))
TEST_MEMORY_BUDGET_MB = max(1, int(os.getenv("JUDGE_TEST_MEMORY_MB", "1024")))
JOBS_PER_WORKER = max(1, int(os.getenv("JUDGE_JOBS_PER_WORKER", "1")))
