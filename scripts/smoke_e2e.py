#!/usr/bin/env python3
"""Run an isolated Online Judge smoke test through AC and WA verdicts."""

from __future__ import annotations

import io
import json
from http.cookies import SimpleCookie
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
    session_cookie: str | None = None,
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
    if session_cookie:
        headers["Cookie"] = f"pandacode_session={session_cookie}"
    request = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = response.read()
            if response.status == 204 or not result:
                return {}
            if "application/json" in response.headers.get("Content-Type", ""):
                payload = json.loads(result)
                cookie_header = response.headers.get("Set-Cookie")
                if cookie_header:
                    cookies = SimpleCookie(cookie_header)
                    if "pandacode_session" in cookies:
                        payload["session_cookie"] = cookies["pandacode_session"].value
                return payload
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


def seed_smoke_admin(project: str, override: Path) -> None:
    seed = (
        "from datetime import datetime, timezone; "
        "from app.database import SessionLocal; from app.models import User; "
        "db=SessionLocal(); user=db.query(User).filter_by(username='owner').one(); "
        "user.email='smoke-owner@example.test'; "
        "user.email_verified_at=datetime.now(timezone.utc); db.commit(); db.close()"
    )
    compose(project, override, "exec", "-T", "backend", "python", "-c", seed)


def upload_twelve_cases(base_url: str, slug: str, token: str) -> int:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as tests:
        for index in range(1, 13):
            a, b = index, 100 - index
            tests.writestr(f"{index}.in", f"{a} {b}\n")
            tests.writestr(f"{index}.out", "100\n")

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
        session_cookie=token,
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
        session_cookie=token,
    )
    events = urllib.request.Request(f"{base_url}/api/submissions/{submission['id']}/events",
                                    headers={"Cookie": f"pandacode_session={token}"})
    with urllib.request.urlopen(events, timeout=15) as stream:
        assert stream.readline().strip() == b"data: refresh"
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        details = api_request(
            base_url, f"/api/submissions/{submission['id']}", session_cookie=token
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
        f'      - "{port}:8000"\n'
        "    environment:\n"
        "      ADMIN_EMAIL: smoke-owner@example.test\n",
        encoding="utf-8",
    )

    started = False
    try:
        print(f"Khởi chạy môi trường cô lập ({project}) ...", flush=True)
        started = True
        compose(project, override, "up", "--build", "-d", "backend", "judge")
        wait_for_api(base_url)
        seed_smoke_admin(project, override)
        auth = api_request(
            base_url, "/api/auth/login", method="POST",
            payload={"username": "owner", "password": env["ADMIN_PASSWORD"]},
        )
        token = auth["session_cookie"]
        profile = api_request(base_url, "/api/auth/me", session_cookie=token)
        if profile["username"] != "owner":
            raise AssertionError("Authenticated profile did not expose its username")
        if not profile["is_admin"]:
            raise AssertionError("owner is not an admin; set ADMIN_EMAIL to the verified owner email in .env")
        activity = api_request(base_url, "/api/stats/activity?from=2026-01-01&to=2026-01-02", session_cookie=token)
        if not isinstance(activity, list):
            raise AssertionError("Per-user activity endpoint did not return a list")
        changed_password = f"smoke-{uuid.uuid4().hex[:16]}"
        changed = api_request(base_url, "/api/settings/password", method="PATCH", session_cookie=token,
                              payload={"current_password": env["ADMIN_PASSWORD"], "new_password": changed_password})
        token = changed["session_cookie"]
        api_request(base_url, "/api/auth/login", method="POST", payload={"username": "owner", "password": changed_password})
        try:
            api_request(base_url, "/api/auth/login", method="POST", payload={"username": "owner", "password": env["ADMIN_PASSWORD"]})
        except RuntimeError as error:
            if "HTTP 401" not in str(error):
                raise
        else:
            raise AssertionError("The previous password remained valid after change")
        print("Profile API, activity alias, and password change: PASS")
        api_request(base_url, "/api/admin/users", method="POST", session_cookie=token,
                    payload={"username":"memberb", "display_name":"Member B", "password":"smoke-member-password"})
        member_token = api_request(base_url, "/api/auth/login", method="POST",
                                   payload={"username":"memberb", "password":"smoke-member-password"})["session_cookie"]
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
            session_cookie=token,
        )
        testcase_count = upload_twelve_cases(base_url, slug, token)
        if testcase_count != 12:
            raise AssertionError(f"Mong đợi 12 testcase, nhận {testcase_count}")
        print("Đã tạo bài và nạp 12 testcase.", flush=True)

        first_submit = time.monotonic()
        accepted = submit_and_wait(
            base_url, slug, token, "a,b=map(int,input().split()); print(a+b)"
        )
        # Faster judges can finish before the per-user submission cooldown expires.
        time.sleep(max(0, 10.5 - (time.monotonic() - first_submit)))
        rejected = submit_and_wait(
            base_url, slug, token,
            "a,b=map(int,input().split()); print(9999 if a==12 else a+b)"
        )
        metrics = api_request(base_url, "/api/admin/judge", session_cookie=token)
        assert metrics["seconds"] > 0 and metrics["ram"] is not None, metrics
        accepted_tests = [item["verdict"] for item in accepted["results"]]
        rejected_tests = [item["verdict"] for item in rejected["results"]]
        print(f"Lời giải đúng: {accepted['verdict']} ({accepted_tests})")
        print(f"Lời giải sai: {rejected['verdict']} ({rejected_tests})")
        if (accepted["verdict"] != "AC" or accepted_tests != ["AC"] * 12
                or accepted["passed_tests"] != 12 or accepted["total_tests"] != 12
                or not accepted.get("is_first_ac")):
            raise AssertionError(f"Lời giải đúng không nhận 12/12 AC: {accepted.get('passed_tests')}/{accepted.get('total_tests')}, first={accepted.get('is_first_ac')}")
        if rejected["verdict"] != "WA" or rejected_tests != ["AC"] * 11 + ["WA"]:
            raise AssertionError("Lời giải sai không nhận 11/12 WA")
        if (rejected["passed_tests"] != 11 or rejected["total_tests"] != 12
                or rejected["score"] != 0 or rejected["is_first_ac"]):
            raise AssertionError("Lời giải 11/12 phải nhận WA và 0 điểm")
        listed = api_request(base_url, f"/api/submissions?limit=100&problem_slug={slug}", session_cookie=token)
        if ([row["id"] for row in listed] != [rejected["id"], accepted["id"]]
                or listed[0]["username"] != "owner" or listed[0]["passed_tests"] != 11):
            raise AssertionError("Danh sách bài nộp không có username hoặc không sắp mới nhất trước")

        suffix = uuid.uuid4().hex[:8]
        sort_fixtures = [
            (f"sort-a-{suffix}", "Sort AAA", ["Alpha"], "easy"),
            (f"sort-m-{suffix}", "Sort MMM", ["Bravo"], "medium"),
            (f"sort-z-{suffix}", "Sort ZZZ", ["Charlie"], "hard"),
        ]
        for fixture_slug, fixture_title, fixture_tags, fixture_difficulty in sort_fixtures:
            api_request(base_url, "/api/problems", method="POST", session_cookie=token, payload={
                "slug": fixture_slug, "title": fixture_title, "statement_md": "Sorting fixture",
                "difficulty": fixture_difficulty, "tags": fixture_tags,
            })
        for field, expected in (
            ("slug", [item[0] for item in sort_fixtures]),
            ("title", [item[0] for item in sort_fixtures]),
            ("group", [item[0] for item in sort_fixtures]),
            ("difficulty", [sort_fixtures[0][0], sort_fixtures[2][0], sort_fixtures[1][0]]),
        ):
            asc = api_request(base_url, f"/api/problems?q=sort&sort={field}&order=asc&page=1&limit=10", session_cookie=token)
            if [item["slug"] for item in asc["items"]] != expected:
                raise AssertionError(f"Sắp xếp asc theo {field} không đúng")
            desc = api_request(base_url, f"/api/problems?q=sort&sort={field}&order=desc&page=1&limit=10", session_cookie=token)
            if [item["slug"] for item in desc["items"]] != list(reversed(expected)):
                raise AssertionError(f"Sắp xếp desc theo {field} không đúng")
        page_one = api_request(base_url, f"/api/problems?q=sort&sort=slug&order=asc&page=1&limit=2", session_cookie=token)
        page_two = api_request(base_url, f"/api/problems?q=sort&sort=slug&order=asc&page=2&limit=2", session_cookie=token)
        if page_one["total"] != 3 or len(page_one["items"]) != 2 or [item["slug"] for item in page_two["items"]] != [sort_fixtures[2][0]]:
            raise AssertionError("Phân trang sắp xếp theo slug không ổn định")
        solvers_desc = api_request(base_url, "/api/problems?sort=solvers&order=desc&page=1&limit=10", session_cookie=token)
        rate_desc = api_request(base_url, "/api/problems?sort=ac_rate&order=desc&page=1&limit=10", session_cookie=token)
        if solvers_desc["items"][0]["slug"] != slug or rate_desc["items"][0]["slug"] != slug:
            raise AssertionError("Sắp xếp theo số người giải hoặc tỉ lệ AC không đưa bài có AC lên đầu")
        print("Problem sorting: all columns, both directions, stable pagination: PASS")
        listed = api_request(base_url, f"/api/submissions?limit=100&problem_slug={slug}", session_cookie=token)
        if ([row["id"] for row in listed] != [rejected["id"], accepted["id"]]
                or listed[0]["username"] != "owner" or listed[0]["passed_tests"] != 11):
            raise AssertionError("Danh sách bài nộp không có username hoặc không sắp mới nhất trước")

        api_request(
            base_url,
            f"/api/problems/{slug}/testcases/1",
            method="PUT",
            payload={"input": "1 99\n", "output": "101\n", "weight": 1, "is_sample": False},
            session_cookie=token,
        )
        rejudge = api_request(
            base_url, f"/api/problems/{slug}/rejudge", method="POST", session_cookie=token
        )
        if rejudge["queued_count"] != 2:
            raise AssertionError(f"Mong đợi chấm lại 2 bài nộp, nhận {rejudge['queued_count']}")

        def wait_existing(submission_id: int) -> dict:
            deadline = time.monotonic() + 240
            while time.monotonic() < deadline:
                details = api_request(
                    base_url, f"/api/submissions/{submission_id}", session_cookie=token
                )
                if details["verdict"] not in {"QUEUED", "RUNNING"}:
                    return details
                time.sleep(2)
            raise TimeoutError(f"Submission {submission_id} chưa chấm lại xong")

        accepted_again = wait_existing(accepted["id"])
        rejected_again = wait_existing(rejected["id"])
        if (accepted_again["verdict"] != "WA"
                or [r["verdict"] for r in accepted_again["results"]] != ["WA"] + ["AC"] * 11
                or accepted_again["is_first_ac"]):
            raise AssertionError("Bài nộp cũ không được chấm lại theo testcase đã sửa")
        if rejected_again["verdict"] != "WA":
            raise AssertionError("Bài nộp sai không giữ verdict WA sau khi chấm lại")
        print(f"Sau khi sửa testcase và chấm lại: {accepted_again['verdict']} ({[r['verdict'] for r in accepted_again['results']]})")

        api_request(base_url, f"/api/problems/{slug}/generation/solutions/reference", method="PUT",
                    payload={"role":"reference","language":"python3","code":"a,b=map(int,input().split()); print(a+b)"}, session_cookie=token)
        generator_code = ("import json,sys\nr=json.load(sys.stdin)\nt=[]\n"
                          "for group,count in r['groups'].items():\n for i in range(count):\n"
                          "  a,b=(1,1) if i==0 else (3,4)\n  t.append({'group':group,'input':f'{a} {b}\\n'})\n"
                          "print(json.dumps(t))\n")
        api_request(base_url, f"/api/problems/{slug}/generation/generator", method="PUT",
                    payload={"code":generator_code,"params":{}}, session_cookie=token)
        generation = api_request(base_url, f"/api/problems/{slug}/generation/runs", method="POST",
                                 payload={"seed":17,"groups":{"small":2,"boundary":0,"random":0,"special":0}}, session_cookie=token)
        generation_deadline = time.monotonic() + 240
        draft = None
        while time.monotonic() < generation_deadline:
            draft = api_request(base_url, f"/api/problems/{slug}/generation/runs/{generation['id']}", session_cookie=token)
            if draft["status"] in {"DRAFT","FAILED"}: break
            time.sleep(2)
        if not draft or draft["status"] != "DRAFT" or [t["output"].strip() for t in draft["tests"]] != ["2","7"]:
            raise AssertionError(f"Generation sandbox không tạo đúng output lời giải mẫu: {draft}")
        applied = api_request(base_url, f"/api/problems/{slug}/generation/runs/{generation['id']}/apply",
                              method="POST", payload={"tests":draft["tests"][:1]}, session_cookie=token)
        if applied["applied_count"] != 1:
            raise AssertionError("Không áp dụng được test từ bản nháp")
        print("Generator sandbox → output từ lời giải mẫu → duyệt và áp dụng: PASS")
        private_slug = f"private-{uuid.uuid4().hex[:10]}"
        api_request(base_url, "/api/problems", method="POST", session_cookie=token,
                    payload={"slug":private_slug,"title":"Private fixture","visibility":"private"})
        api_request(base_url, f"/api/problems/{private_slug}/testcases/manual", method="POST", session_cookie=token,
                    payload={"input":"1 1\n","output":"2\n"})
        private_submission = submit_and_wait(base_url, private_slug, token,
            "a,b=map(int,input().split()); print(a+b)")
        other_profile = api_request(base_url, "/api/users/owner/profile", session_cookie=member_token)
        if other_profile["total_submissions"] != 2:
            raise AssertionError("Private submissions leaked through another user's profile")
        other_submissions = api_request(base_url, "/api/submissions?limit=100", session_cookie=member_token)
        if any(row["id"] == private_submission["id"] for row in other_submissions):
            raise AssertionError("Private submission appeared in another user's list")
        visible = api_request(base_url, "/api/problems?limit=100", session_cookie=member_token)
        if any(item["slug"] == private_slug for item in visible):
            raise AssertionError("A member saw a private problem in the list")
        for path, method, payload in [
            (f"/api/problems/{private_slug}", "GET", None),
            ("/api/submissions", "POST", {"problem_slug":private_slug,"language":"python3","code":"print(1)"}),
        ]:
            try:
                api_request(base_url, path, method=method, payload=payload, session_cookie=member_token)
            except RuntimeError as error:
                if "HTTP 404" not in str(error):
                    raise
            else:
                raise AssertionError(f"Member accessed private problem via {method} {path}")
        print("Private problem + submissions/profile hidden from other users: PASS")
        api_request(base_url, "/api/admin/users", method="POST", session_cookie=token,
                    payload={"username":"memberc", "display_name":"Member C", "password":"smoke-memberc-password"})
        member_c_token = api_request(base_url, "/api/auth/login", method="POST",
            payload={"username":"memberc", "password":"smoke-memberc-password"})["session_cookie"]
        group = api_request(base_url, "/api/groups", method="POST", session_cookie=token,
                            payload={"name":"Smoke Group"})
        api_request(base_url, f"/api/groups/{group['id']}/members", method="POST", session_cookie=token,
                    payload={"username":"memberb"})
        group_slug = f"group-{uuid.uuid4().hex[:10]}"
        api_request(base_url, "/api/problems", method="POST", session_cookie=token,
                    payload={"slug":group_slug,"title":"Group fixture","visibility":"group","group_id":group["id"]})
        member_problems = api_request(base_url, "/api/problems?limit=100", session_cookie=member_token)
        outsider_problems = api_request(base_url, "/api/problems?limit=100", session_cookie=member_c_token)
        if not any(item["slug"] == group_slug for item in member_problems):
            raise AssertionError("Group member did not see the group problem")
        if any(item["slug"] == group_slug for item in outsider_problems):
            raise AssertionError("Nonmember saw the group problem in the list")
        for path, method, payload in [
            (f"/api/problems/{group_slug}", "GET", None),
            (f"/api/groups/{group['id']}", "GET", None),
            ("/api/submissions", "POST", {"problem_slug":group_slug,"language":"python3","code":"print(1)"}),
        ]:
            try:
                api_request(base_url, path, method=method, payload=payload, session_cookie=member_c_token)
            except RuntimeError as error:
                if "HTTP 404" not in str(error):
                    raise
            else:
                raise AssertionError(f"Nonmember accessed group resource via {method} {path}")
        for path, method, payload in [
            (f"/api/groups/{group['id']}", "PATCH", {"name":"Unauthorized rename"}),
            (f"/api/groups/{group['id']}/members", "POST", {"username":"memberb"}),
        ]:
            try:
                api_request(base_url, path, method=method, payload=payload, session_cookie=member_c_token)
            except RuntimeError as error:
                if "HTTP 403" not in str(error):
                    raise
            else:
                raise AssertionError(f"Non-admin managed group via {method} {path}")
        api_request(base_url, f"/api/groups/{group['id']}/members", method="POST", session_cookie=token,
                    payload={"username":"memberc"})
        api_request(base_url, f"/api/groups/{group['id']}/members/memberc", method="DELETE", session_cookie=token)
        api_request(base_url, f"/api/groups/{group['id']}/members", method="POST", session_cookie=token,
                    payload={"username":"memberc"})
        api_request(base_url, f"/api/groups/{group['id']}/leave", method="POST", session_cookie=member_c_token)
        if any(item["username"] == "memberc" for item in api_request(
                base_url, f"/api/groups/{group['id']}", session_cookie=member_token)["members"]):
            raise AssertionError("Member was not removed after leaving the group")
        api_request(base_url, f"/api/groups/{group['id']}", method="PATCH", session_cookie=token,
                    payload={"name":"Renamed Smoke Group"})
        api_request(base_url, f"/api/groups/{group['id']}", method="DELETE", session_cookie=token)
        if api_request(base_url, f"/api/problems/{group_slug}", session_cookie=token)["visibility"] != "private":
            raise AssertionError("Deleting a group did not lock its problems as private")
        print("Group list/detail, member authorization, group problem privacy, and management: PASS")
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
