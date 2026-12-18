"""Run with Get-Content -Raw scripts/smoke_judge.py | docker compose exec -T judge python -"""
from time import monotonic

import docker

from app.worker import load_languages, run_job


class LocalBackend:
    def __init__(self):
        self.progress_log = []

    def testcase(self, digest):
        return digest.encode()

    def progress(self, job_id, payload):
        self.progress_log.append(payload["current_test"])


def check(language, code, expected, time_limit=1500):
    backend = LocalBackend()
    cases = [{"idx": i, "in_hash": str(i), "out_hash": str(i), "is_sample": i == 1}
             for i in range(1, len(expected) + 1)]
    job = {"attempt": 1, "language": language, "code": code, "testcases": cases,
           "problem": {"memory_limit_mb": 256, "time_limit_ms": time_limit}}
    start = monotonic()
    result = run_job(job, backend, 1, client, languages)
    print(language, result["verdict"], round(monotonic() - start, 2), "s", flush=True)
    assert [r["verdict"] for r in result["results"]] == expected, result
    assert [r["test_idx"] for r in result["results"]] == list(range(1, len(cases) + 1))
    if expected[0] != "CE":
        assert backend.progress_log == list(range(len(cases) + 1))
        assert result["passed_tests"] == expected.count("AC")
        assert result["results"][0]["sample_actual"].strip() == "1"
    return result


if __name__ == "__main__":
    client = docker.from_env()
    languages = load_languages()
    check("python3", "print(input())", ["AC"] * 10)
    check("cpp17", "#include <iostream>\nint main(){int x;std::cin>>x;std::cout<<x;}", ["AC"] * 10)
    mixed = check("python3", """
import sys, time
x = int(input())
print("diagnostic", file=sys.stderr)
if x == 1: time.sleep(0.1)
if x == 3: sys.exit(1)
if x == 4: time.sleep(3)
print(1)
""", ["AC", "WA", "RE", "TLE"], 600)
    assert mixed["verdict"] == "RE"
    assert mixed["results"][0]["log"].strip() == "diagnostic"
    assert all(not row["log"] for row in mixed["results"][1:])
    assert check("cpp17", "invalid code", ["CE"] * 2)["verdict"] == "CE"
