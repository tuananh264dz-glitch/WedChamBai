#!/usr/bin/env python3
"""Run an isolated Online Judge smoke test through AC and WA verdicts."""

from __future__ import annotations

import io
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.yml"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def read_env_file() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if match:
            values[match.group(1)] = match.group(2).strip("\"'")
    if not values.get("ADMIN_PASSWORD"):
        raise RuntimeError("ADMIN_PASSWORD chưa được đặt trong file .env")
    return values


def compose(project: str, override: Path, *args: str) -> None:
    command = [
        "docker", "compose", "--project-name", project,
        "-f", str(COMPOSE_FILE), "-f", str(override), *args,
    ]
    subprocess.run(command, cwd=ROOT, check=True, timeout=900)


def api_request(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    token: str | None = None,
    content_type: str = "application/json",
    body: bytes | None = None,
) -> dict | bytes:
    headers: dict[str, str] = {}
    data = body
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = content_type
    elif body is not None:
        headers["Content-Type"] = content_type
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = response.read()
            if "application/json" in response.headers.get("Content-Type", ""):
                return json.loads(result)
            return result
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path}: HTTP {error.code}: {details}") from error


def wait_for_api(base_url: str, timeout: int = 180) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=3) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(2)
    raise TimeoutError("Backend không healthy sau 180 giây")


def upload_two_cases(base_url: str, slug: str, token: str) -> int:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as tests:
        tests.writestr("1.in", "2 3\n")
        tests.writestr("1.out", "5\n")
        tests.writestr("2.in", "-8 10\n")
        tests.writestr("2.out", "2\n")

    boundary = f"----oj-smoke-{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="archive"; filename="tests.zip"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    ).encode("ascii") + archive.getvalue() + f"\r\n--{boundary}--\r\n".encode("ascii")
    result = api_request(
        base_url,
        f"/api/problems/{slug}/testcases",
        method="POST",
        token=token,
        content_type=f"multipart/form-data; boundary={boundary}",
        body=body,
    )
    return int(result["testcase_count"])


def submit_and_wait(base_url: str, slug: str, token: str, code: str) -> dict:
    submission = api_request(
        base_url,
        "/api/submissions",
        method="POST",
        payload={"problem_slug": slug, "language": "python3", "code": code},
        token=token,
    )
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        details = api_request(
            base_url, f"/api/submissions/{submission['id']}", token=token
        )
        if details["verdict"] not in {"QUEUED", "RUNNING"}:
            return details
        time.sleep(2)
    raise TimeoutError(f"Submission {submission['id']} chưa có verdict sau 240 giây")


def main() -> int:
    if not COMPOSE_FILE.is_file():
        raise RuntimeError(f"Không tìm thấy {COMPOSE_FILE}")
    if shutil.which("docker") is None:
        raise RuntimeError("Không tìm thấy Docker CLI trong PATH")

    env = read_env_file()
    project = f"oj-smoke-{uuid.uuid4().hex[:10]}"
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    temp_dir = Path(tempfile.mkdtemp(prefix="oj-smoke-compose-"))
    override = temp_dir / "compose.override.yml"
    override.write_text(
        "services:\n"
        "  backend:\n"
        "    ports: !override\n"
        f'      - "{port}:8000"\n',
        encoding="utf-8",
    )

    started = False
    try:
        print(f"Khởi chạy môi trường cô lập ({project}) ...", flush=True)
        started = True
        compose(project, override, "up", "--build", "-d", "backend", "judge")
        wait_for_api(base_url)
        auth = api_request(
            base_url, "/api/auth/login", method="POST",
            payload={"password": env["ADMIN_PASSWORD"]},
        )
        token = auth["access_token"]
        slug = f"smoke-{uuid.uuid4().hex[:12]}"
        api_request(
            base_url,
            "/api/problems",
            method="POST",
            payload={
                "slug": slug,
                "title": "Isolated End-to-End Smoke Test",
                "statement_md": "Read two integers and output their sum.",
                "input_format": "Two integers a and b.",
                "output_format": "Print a+b.",
                "constraints": "-100 <= a,b <= 100",
                "time_limit_ms": 3000,
                "memory_limit_mb": 256,
                "samples": [{"input": "2 3", "output": "5"}],
                "difficulty": "easy",
                "tags": ["smoke-test"],
            },
            token=token,
        )
        testcase_count = upload_two_cases(base_url, slug, token)
        if testcase_count != 2:
            raise AssertionError(f"Mong đợi 2 testcase, nhận {testcase_count}")
        print("Đã tạo bài và nạp 2 testcase.", flush=True)

        accepted = submit_and_wait(
            base_url, slug, token, "a,b=map(int,input().split()); print(a+b)"
        )
        rejected = submit_and_wait(base_url, slug, token, "print(9999)")
        accepted_tests = [item["verdict"] for item in accepted["results"]]
        rejected_tests = [item["verdict"] for item in rejected["results"]]
        print(f"Lời giải đúng: {accepted['verdict']} ({accepted_tests})")
        print(f"Lời giải sai: {rejected['verdict']} ({rejected_tests})")
        if accepted["verdict"] != "AC" or accepted_tests != ["AC", "AC"]:
            raise AssertionError("Lời giải đúng không nhận AC trên cả hai testcase")
        if rejected["verdict"] != "WA" or rejected_tests != ["WA", "WA"]:
            raise AssertionError("Lời giải sai không nhận WA trên cả hai testcase")

        api_request(
            base_url,
            f"/api/problems/{slug}/testcases/1",
            method="PUT",
            payload={"input": "2 3\n", "output": "6\n", "weight": 1, "is_sample": False},
            token=token,
        )
        rejudge = api_request(
            base_url, f"/api/problems/{slug}/rejudge", method="POST", token=token
        )
        if rejudge["queued_count"] != 2:
            raise AssertionError(f"Mong đợi chấm lại 2 bài nộp, nhận {rejudge['queued_count']}")

        def wait_existing(submission_id: int) -> dict:
            deadline = time.monotonic() + 240
            while time.monotonic() < deadline:
                details = api_request(
                    base_url, f"/api/submissions/{submission_id}", token=token
                )
                if details["verdict"] not in {"QUEUED", "RUNNING"}:
                    return details
                time.sleep(2)
            raise TimeoutError(f"Submission {submission_id} chưa chấm lại xong")

        accepted_again = wait_existing(accepted["id"])
        rejected_again = wait_existing(rejected["id"])
        if accepted_again["verdict"] != "WA" or [r["verdict"] for r in accepted_again["results"]] != ["WA", "AC"]:
            raise AssertionError("Bài nộp cũ không được chấm lại theo testcase đã sửa")
        if rejected_again["verdict"] != "WA":
            raise AssertionError("Bài nộp sai không giữ verdict WA sau khi chấm lại")
        print(f"Sau khi sửa testcase và chấm lại: {accepted_again['verdict']} ({[r['verdict'] for r in accepted_again['results']]})")

        api_request(
            base_url,
            f"/api/problems/{slug}/generation/solutions/reference",
            method="PUT",
            payload={"role": "reference", "language": "python3",
                     "code": "a,b=map(int,input().split()); print(a+b)"},
            token=token,
        )
        generator_code = (
            "import json,sys\n"
            "request=json.load(sys.stdin)\n"
            "tests=[]\n"
            "for group,count in request['groups'].items():\n"
            " for index in range(count):\n"
            "  a,b=((1,1) if index==0 else (3,4))\n"
            "  tests.append({'group':group,'input':f'{a} {b}\\n'})\n"
            "print(json.dumps(tests))\n"
        )
        api_request(
            base_url,
            f"/api/problems/{slug}/generation/generator",
            method="PUT",
            payload={"code": generator_code, "params": {}},
            token=token,
        )
        generation = api_request(
            base_url,
            f"/api/problems/{slug}/generation/runs",
            method="POST",
            payload={"seed": 17, "groups": {"small": 2, "boundary": 0, "random": 0, "special": 0}},
            token=token,
        )
        generation_deadline = time.monotonic() + 240
        generation_draft = None
        while time.monotonic() < generation_deadline:
            generation_draft = api_request(
                base_url,
                f"/api/problems/{slug}/generation/runs/{generation['id']}",
                token=token,
            )
            if generation_draft["status"] in {"DRAFT", "FAILED"}:
                break
            time.sleep(2)
        if not generation_draft or generation_draft["status"] != "DRAFT":
            raise AssertionError(f"Sinh test thất bại: {generation_draft}")
        generated_tests = generation_draft["tests"]
        if [item["output"].strip() for item in generated_tests] != ["2", "7"]:
            raise AssertionError("Output testcase không được chạy từ lời giải mẫu như mong đợi")
        applied = api_request(
            base_url,
            f"/api/problems/{slug}/generation/runs/{generation['id']}/apply",
            method="POST",
            payload={"tests": generated_tests[:1]},
            token=token,
        )
        if applied["applied_count"] != 1:
            raise AssertionError("Không áp dụng được testcase đã chọn từ bản nháp")
        print("Generator chạy sandbox, lời giải mẫu tạo output, duyệt và áp dụng test: PASS")
        print("SMOKE TEST PASS", flush=True)
        return 0
    finally:
        if started:
            print("Dừng project và xóa các volume thử nghiệm riêng ...", flush=True)
            try:
                compose(project, override, "down", "--volumes", "--remove-orphans")
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                print(
                    f"Không dọn được toàn bộ project {project}: {error}. "
                    "Có thể dọn thủ công bằng lệnh docker compose down --volumes.",
                    file=sys.stderr,
                )
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"SMOKE TEST FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
