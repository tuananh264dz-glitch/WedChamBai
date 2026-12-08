from __future__ import annotations

import hashlib
import base64
import json
import logging
import os
import shlex
import threading
import time
from pathlib import Path

import docker
import httpx
import yaml
from docker.types import Ulimit

from app.config import (
    BACKEND_URL,
    CACHE_DIR,
    COMPILE_TIMEOUT_SECONDS,
    HEARTBEAT_INTERVAL_SECONDS,
    JUDGE_SECRET,
    LANGUAGES_FILE,
    MAX_TESTCASE_BYTES,
    POLL_INTERVAL_SECONDS,
)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("judge")
AUTH = {"Authorization": f"Bearer {JUDGE_SECRET}"}


class Backend:
    def __init__(self):
        self.client = httpx.Client(base_url=BACKEND_URL, headers=AUTH, timeout=30)

    def claim(self):
        response = self.client.post("/api/internal/jobs/claim")
        response.raise_for_status()
        payload = response.json()
        return payload if payload.get("job_id") else None

    def heartbeat(self, job_id: int):
        response = self.client.post(f"/api/internal/jobs/{job_id}/heartbeat")
        response.raise_for_status()

    def report(self, job_id: int, payload: dict):
        response = self.client.post(f"/api/internal/jobs/{job_id}/result", json=payload)
        response.raise_for_status()

    def progress(self, job_id: int, payload: dict):
        response = self.client.post(f"/api/internal/jobs/{job_id}/progress", json=payload)
        response.raise_for_status()

    def report_run(self, job_id: int, payload: dict):
        response = self.client.post(f"/api/internal/jobs/{job_id}/run-result", json=payload)
        response.raise_for_status()

    def report_generation(self, job_id: int, payload: dict):
        response = self.client.post(f"/api/internal/jobs/{job_id}/generation-result", json=payload)
        response.raise_for_status()

    def fail(self, job_id: int, error: str):
        response = self.client.post(f"/api/internal/jobs/{job_id}/failure", json={"error": error[:2000]})
        response.raise_for_status()

    def testcase(self, digest: str) -> bytes:
        target = CACHE_DIR / digest[:2] / digest
        if target.is_file():
            content = target.read_bytes()
            if hashlib.sha256(content).hexdigest() == digest:
                return content
            target.unlink(missing_ok=True)

        response = self.client.get(f"/api/internal/testcases/{digest}")
        response.raise_for_status()
        content = response.content
        if len(content) > MAX_TESTCASE_BYTES:
            raise ValueError(f"testcase {digest} exceeds MAX_TESTCASE_BYTES")
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"backend returned corrupt testcase object {digest}")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_bytes(content)
        temp.replace(target)
        return content


def normalize_output(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in text.split("\n")).rstrip()


def read_container_file(container, path: str, limit: int = 4096) -> bytes:
    if limit < 0:
        raise ValueError("file read limit must be non-negative")
    quoted_path = shlex.quote(path)
    shell = f"test -f {quoted_path} && test ! -L {quoted_path} && exec /usr/bin/head -c {limit} -- {quoted_path}"
    result = container.exec_run(
        ["/usr/bin/timeout", "-k", "1s", "2s", "/bin/sh", "-lc", shell], demux=False)
    if result.exit_code != 0:
        raise RuntimeError(f"Không thể đọc file thường trong sandbox: {path}.")
    output = result.output or b""
    return output[:limit]


class Heartbeat:
    def __init__(self, backend: Backend, job_id: int):
        self.backend, self.job_id = backend, job_id
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.stop_event.set()
        self.thread.join(timeout=2)

    def _run(self):
        while not self.stop_event.wait(HEARTBEAT_INTERVAL_SECONDS):
            try:
                self.backend.heartbeat(self.job_id)
            except Exception:
                log.exception("Heartbeat failed for job %s", self.job_id)


class Sandbox:
    def __init__(self, docker_client, language: dict, memory_mb: int):
        self.docker_client = docker_client
        self.language = language
        self.memory_mb = max(1, memory_mb)
        self.container = None

    def __enter__(self):
        tmpfs_mb = max(64, min(128, self.memory_mb // 2))
        try:
            self.docker_client.images.get(self.language["image"])
        except docker.errors.ImageNotFound:
            log.info("Pulling sandbox image %s", self.language["image"])
            self.docker_client.images.pull(self.language["image"])
        self.container = self.docker_client.containers.create(
            image=self.language["image"],
            command=["sleep infinity"],
            entrypoint=["/bin/sh", "-lc"],
            user="65534:65534",
            network_mode="none",
            read_only=True,
            tmpfs={"/tmp": f"rw,exec,nosuid,nodev,size={tmpfs_mb}m,uid=65534,gid=65534"},
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            pids_limit=64,
            mem_limit=f"{self.memory_mb}m",
            nano_cpus=1_000_000_000,
            ulimits=[Ulimit(name="nproc", soft=64, hard=64), Ulimit(name="core", soft=0, hard=0)],
            detach=True,
            auto_remove=False,
        )
        try:
            self.container.start()
            mkdir = self.container.exec_run(["mkdir", "-p", "/tmp/work"], user="65534:65534")
            if mkdir.exit_code != 0:
                raise RuntimeError("Unable to create sandbox work directory")
        except Exception:
            self.container.remove(force=True, v=True)
            self.container = None
            raise
        return self

    def __exit__(self, *_exc):
        if self.container:
            try:
                self.container.remove(force=True, v=True)
            except docker.errors.NotFound:
                pass

    def snapshot_workdir(self) -> bytes:
        command = ("test -d /tmp/work && test ! -L /tmp/work && cd /tmp/work && "
                   "/usr/bin/find . -type f -print0 | /bin/tar --create --file=- --null --files-from=-")
        result = self.container.exec_run(
            ["/usr/bin/timeout", "-k", "1s", "10s", "/bin/sh", "-lc", command], demux=True)
        archive, error = result.output or (b"", b"")
        if result.exit_code != 0:
            detail = (error or b"").decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"Unable to package compiled files: {detail or result.exit_code}")
        return archive

    def restore_workdir(self, archive: bytes):
        exec_id = self.docker_client.api.exec_create(
            self.container.id,
            ["/usr/bin/timeout", "-k", "1s", "10s", "/bin/tar", "-xf", "-", "-C", "/tmp/work"],
            stdin=True, stdout=False, stderr=False, user="65534:65534", workdir="/tmp/work",
        )
        stream = self.docker_client.api.exec_start(exec_id["Id"], socket=True, tty=False)
        try:
            stream._sock.sendall(archive)
            stream._sock.close()
        finally:
            stream.close()
        deadline = time.monotonic() + 12
        status = self.docker_client.api.exec_inspect(exec_id["Id"])
        while status.get("Running") and time.monotonic() < deadline:
            time.sleep(0.02)
            status = self.docker_client.api.exec_inspect(exec_id["Id"])
        if status.get("Running") or status.get("ExitCode") != 0:
            raise RuntimeError("Unable to copy compiled files into testcase sandbox")

    def upload(self, entries: dict[str, bytes]):
        for name, content in entries.items():
            if Path(name).name != name or name in {".", ".."}:
                raise ValueError("invalid sandbox filename")
            encoded = base64.b64encode(content)
            command = (f"head -c {len(encoded)} | base64 -d > /tmp/work/{shlex.quote(name)} "
                       "2>/tmp/work/copy.err")
            exec_id = self.docker_client.api.exec_create(
                self.container.id, ["/bin/sh", "-lc", command], stdin=True,
                stdout=False, stderr=False, user="65534:65534", workdir="/tmp/work",
            )
            stream = self.docker_client.api.exec_start(exec_id["Id"], socket=True, tty=False)
            try:
                stream._sock.sendall(encoded)
                stream._sock.close()
            finally:
                stream.close()
            deadline = time.monotonic() + 3
            status = self.docker_client.api.exec_inspect(exec_id["Id"])
            while status.get("Running") and time.monotonic() < deadline:
                time.sleep(0.02)
                status = self.docker_client.api.exec_inspect(exec_id["Id"])
            if status.get("Running") or status.get("ExitCode") != 0:
                error = read_container_file(self.container, "/tmp/work/copy.err").decode("utf-8", errors="replace")
                raise RuntimeError(f"Unable to copy {name} into sandbox: {error}")

    def execute(self, command: list[str], timeout_seconds: float, stdin_path: str | None = None,
                stdout_path: str | None = None, stderr_path: str | None = None):
        quoted = shlex.join(command)
        shell = f"/usr/bin/timeout -k 1s {timeout_seconds:.3f}s {quoted}"
        if stdin_path:
            shell += f" < {shlex.quote(stdin_path)}"
        if stdout_path:
            shell += f" > {shlex.quote(stdout_path)}"
        if stderr_path:
            shell += f" 2> {shlex.quote(stderr_path)}"
        return self.container.exec_run(["/bin/sh", "-lc", shell], workdir="/tmp/work", demux=True)

    def execute_test(self, command: list[str], timeout_seconds: float, input_path: str,
                     output_path: str, error_path: str):
        quoted_command = shlex.join(command)
        body = "\n".join([
            "ulimit -f 40960",
            f"{quoted_command} < {shlex.quote(input_path)} > {shlex.quote(output_path)} 2> {shlex.quote(error_path)} &",
            "child=$!",
            "peak=0",
            "while kill -0 \"$child\" 2>/dev/null; do",
            "  current=$(cat /sys/fs/cgroup/memory.current 2>/dev/null || cat /sys/fs/cgroup/memory/memory.usage_in_bytes 2>/dev/null || echo 0)",
            "  case \"$current\" in ''|*[!0-9]*) current=0;; esac",
            "  if [ \"$current\" -gt \"$peak\" ]; then peak=$current; printf '%s\\n' \"$peak\" > /tmp/work/run.memory; fi",
            "  sleep 0.01",
            "done",
            "wait \"$child\"",
            "status=$?",
            "printf '%s\\n' \"$peak\" > /tmp/work/run.memory",
            "exit \"$status\"",
        ])
        shell = f"/usr/bin/timeout -k 1s {timeout_seconds:.3f}s /bin/sh -c {shlex.quote(body)}"
        return self.container.exec_run(["/bin/sh", "-lc", shell], workdir="/tmp/work", demux=True)

    def compile(self):
        command = self.language.get("compile")
        if not command:
            return 0, b""
        result = self.execute(command, COMPILE_TIMEOUT_SECONDS,
                              stdout_path="/tmp/work/compile.out", stderr_path="/tmp/work/compile.err")
        log_bytes = read_container_file(self.container, "/tmp/work/compile.err")
        return result.exit_code, log_bytes


def run_job(job: dict, backend: Backend, job_id: int, docker_client, languages: dict) -> dict:
    problem = job["problem"]
    language_key = job["language"]
    if language_key not in languages:
        raise ValueError(f"unsupported language from backend: {language_key}")
    language = languages[language_key]
    testcases = job["testcases"]
    memory_limit_mb = int(problem["memory_limit_mb"])
    time_limit_ms = int(problem["time_limit_ms"])

    entries = {language["source"]: job["code"].encode("utf-8")}
    testcase_inputs = {}
    expected_outputs = {}
    for testcase in testcases:
        idx = int(testcase["idx"])
        testcase_inputs[idx] = backend.testcase(testcase["in_hash"])
        expected_outputs[idx] = backend.testcase(testcase["out_hash"])

    test_results = []
    max_time_ms = 0
    max_memory_kb = 0
    verdicts = []
    with Sandbox(docker_client, language, memory_limit_mb) as sandbox:
        sandbox.upload(entries)
        compile_start = time.monotonic()
        compile_exit, compile_log = sandbox.compile()
        compile_ms = int((time.monotonic() - compile_start) * 1000)
        max_time_ms = max(max_time_ms, compile_ms)
        if compile_exit != 0:
            for testcase in testcases:
                test_results.append({"test_idx": int(testcase["idx"]), "verdict": "CE",
                                     "time_ms": compile_ms, "memory_kb": 0,
                                     "log": compile_log.decode("utf-8", errors="replace")[:4096]})
            return {"verdict": "CE", "score": 0, "time_ms": compile_ms,
                    "memory_kb": 0, "results": test_results}
        build_archive = sandbox.snapshot_workdir()

    backend.progress(job_id, {"phase": "TESTING", "current_test": 0})
    for testcase in testcases:
        with Sandbox(docker_client, language, memory_limit_mb) as sandbox:
            sandbox.restore_workdir(build_archive)
            idx = int(testcase["idx"])
            sandbox.upload({"case.in": testcase_inputs[idx]})
            run_command = [part.format(java_heap_mb=max(16, int(memory_limit_mb * 0.70)))
                           for part in language["run"]]
            started = time.monotonic()
            result = sandbox.execute_test(run_command, max(0.001, time_limit_ms / 1000),
                                          input_path="/tmp/work/case.in",
                                          output_path="/tmp/work/case.actual",
                                          error_path="/tmp/work/case.err")
            elapsed_ms = int((time.monotonic() - started) * 1000)
            max_time_ms = max(max_time_ms, elapsed_ms)
            memory_text = read_container_file(sandbox.container, "/tmp/work/run.memory", limit=100)
            try:
                test_memory_kb = int(memory_text.strip()) // 1024
            except ValueError:
                test_memory_kb = 0
            max_memory_kb = max(max_memory_kb, test_memory_kb)
            stderr = read_container_file(sandbox.container, "/tmp/work/case.err")
            actual = read_container_file(sandbox.container, "/tmp/work/case.actual", limit=MAX_TESTCASE_BYTES)
            code = result.exit_code

            if code == 153:
                verdict = "OLE"
            elif code == 124:
                verdict = "TLE"
            elif code in (137, 143) and test_memory_kb >= memory_limit_mb * 1024 * 0.90:
                verdict = "MLE"
            elif code != 0:
                verdict = "RE"
            elif test_memory_kb > memory_limit_mb * 1024:
                verdict = "MLE"
            elif normalize_output(actual) != normalize_output(expected_outputs[idx]):
                verdict = "WA"
            else:
                verdict = "AC"

            verdicts.append(verdict)
            test_result = {"test_idx": idx, "verdict": verdict, "time_ms": elapsed_ms,
                           "memory_kb": test_memory_kb,
                           "log": stderr.decode("utf-8", errors="replace")[:4096]
                                  if testcase.get("is_sample") else ""}
            if testcase.get("is_sample"):
                sample_input = testcase_inputs[idx]
                sample_expected = expected_outputs[idx]
                sample_actual = actual
                sample_truncated = any(len(value) > 100_000
                                        for value in (sample_input, sample_expected, sample_actual))
                test_result.update({
                    "sample_input": sample_input[:100_000].decode("utf-8", errors="replace"),
                    "sample_expected": sample_expected[:100_000].decode("utf-8", errors="replace"),
                    "sample_actual": sample_actual[:100_000].decode("utf-8", errors="replace"),
                    "sample_truncated": sample_truncated,
                })
            test_results.append(test_result)
            backend.progress(job_id, {"phase": "TESTING", "current_test": idx,
                                      "test_result": test_result})

    score = float(problem.get("total_points", 100)) if verdicts and all(v == "AC" for v in verdicts) else 0
    ac_count = sum(verdict == "AC" for verdict in verdicts)
    aggregate = "AC" if verdicts and ac_count == len(verdicts) else next(
        (v for v in ("CE", "RE", "TLE", "MLE", "OLE", "WA") if v in verdicts), "WA")
    return {"verdict": aggregate, "score": score, "passed_tests": ac_count, "total_tests": len(testcases), "time_ms": max_time_ms,
            "memory_kb": max_memory_kb, "results": test_results}


MAX_GENERATOR_OUTPUT_BYTES = 64 * 1024 * 1024


def bounded_container_file(container, path: str, limit: int) -> bytes:
    content = read_container_file(container, path, limit=limit + 1)
    if len(content) > limit:
        raise ValueError(f"Output vượt giới hạn {limit // (1024 * 1024)} MB.")
    return content


def generate_inputs(job: dict, docker_client, languages: dict) -> list[dict]:
    request = job["request"]
    groups = request["groups"]
    count = sum(int(value) for value in groups.values())
    request_json = {"seed": request["seed"], "groups": groups,
                    "params": job["generator"].get("params", {}), "problem": job["problem"]}
    python_language = languages["python3"]
    with Sandbox(docker_client, python_language, 256) as sandbox:
        sandbox.upload({"generator.py": job["generator"]["code"].encode("utf-8"),
                        "request.json": json.dumps(request_json, ensure_ascii=False).encode("utf-8")})
        limited_command = ["/bin/sh", "-lc", "ulimit -f 131072; exec python3 generator.py"]
        result = sandbox.execute(limited_command, 10, stdin_path="/tmp/work/request.json",
                                 stdout_path="/tmp/work/generated.json", stderr_path="/tmp/work/generator.err")
        if result.exit_code != 0:
            detail = read_container_file(sandbox.container, "/tmp/work/generator.err").decode("utf-8", errors="replace")
            raise RuntimeError(f"Generator lỗi hoặc quá 10 giây: {detail[:1000] or result.exit_code}")
        raw = bounded_container_file(sandbox.container, "/tmp/work/generated.json", MAX_GENERATOR_OUTPUT_BYTES)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Generator phải in một JSON array hợp lệ ra stdout.") from exc
    if not isinstance(payload, list) or len(payload) != count or len(payload) > int(request.get("max_tests", 30)):
        raise ValueError(f"Generator cần trả đúng {count} testcase trong một JSON array.")
    actual_counts = {group: 0 for group in ("small", "boundary", "random", "special")}
    tests = []
    for position, item in enumerate(payload, start=1):
        if not isinstance(item, dict) or item.get("group") not in actual_counts or not isinstance(item.get("input"), str):
            raise ValueError(f"Test #{position} cần có group hợp lệ và input dạng chuỗi.")
        input_bytes = item["input"].encode("utf-8")
        if len(input_bytes) > 20 * 1024 * 1024:
            raise ValueError(f"Input testcase #{position} vượt quá 20 MB.")
        group = item["group"]
        actual_counts[group] += 1
        tests.append({"input": item["input"], "group": group, "output": "", "keep": True})
    if actual_counts != {group: int(groups.get(group, 0)) for group in actual_counts}:
        raise ValueError(f"Số lượng test theo nhóm không khớp. Nhận được: {actual_counts}.")
    return tests


def run_solution_on_inputs(solution: dict, tests: list[dict], problem: dict, docker_client,
                           languages: dict, *, only_group: str | None = None) -> None:
    language_key = solution["language"]
    if language_key not in languages:
        raise ValueError(f"Ngôn ngữ lời giải không hỗ trợ: {language_key}")
    language = languages[language_key]
    selected = [(index, test) for index, test in enumerate(tests) if only_group is None or test["group"] == only_group]
    with Sandbox(docker_client, language, int(problem["memory_limit_mb"])) as sandbox:
        sandbox.upload({language["source"]: solution["code"].encode("utf-8")})
        compile_exit, compile_log = sandbox.compile()
        if compile_exit != 0:
            raise RuntimeError(f"Lời giải mẫu biên dịch lỗi: {compile_log.decode('utf-8', errors='replace')[:1000]}")
        for index, test in selected:
            sandbox.upload({"case.in": test["input"].encode("utf-8")})
            command = [part.format(java_heap_mb=max(16, int(problem["memory_limit_mb"] * 0.70)))
                       for part in language["run"]]
            result = sandbox.execute_test(command, max(0.001, int(problem["time_limit_ms"]) / 1000),
                                          input_path="/tmp/work/case.in", output_path="/tmp/work/case.actual",
                                          error_path="/tmp/work/case.err")
            if result.exit_code != 0:
                error = read_container_file(sandbox.container, "/tmp/work/case.err").decode("utf-8", errors="replace")
                reason = "quá giới hạn thời gian" if result.exit_code == 124 else f"kết thúc mã {result.exit_code}"
                raise RuntimeError(f"Lời giải mẫu lỗi ở testcase #{index + 1} ({reason}): {error[:800]}")
            output = bounded_container_file(sandbox.container, "/tmp/work/case.actual", 20 * 1024 * 1024)
            if len(output) + len(test["input"].encode("utf-8")) > 20 * 1024 * 1024:
                raise ValueError(f"Input và output của testcase #{index + 1} vượt quá 20 MB.")
            if only_group is None:
                test["output"] = output.decode("utf-8", errors="replace")
            else:
                test["brute_output"] = output.decode("utf-8", errors="replace")


def validate_inputs(validator_code: str, tests: list[dict], docker_client, languages: dict) -> list[str]:
    warnings = []
    with Sandbox(docker_client, languages["python3"], 128) as sandbox:
        sandbox.upload({"validator.py": validator_code.encode("utf-8")})
        for index, test in enumerate(tests, start=1):
            sandbox.upload({"case.in": test["input"].encode("utf-8")})
            result = sandbox.execute(["/bin/sh", "-lc", "ulimit -f 2048; exec python3 validator.py"], 2, stdin_path="/tmp/work/case.in",
                                     stdout_path="/tmp/work/validator.out", stderr_path="/tmp/work/validator.err")
            if result.exit_code != 0:
                detail = read_container_file(sandbox.container, "/tmp/work/validator.err").decode("utf-8", errors="replace")
                warnings.append(f"Input test #{index} không qua validator (exit {result.exit_code}): {detail[:400]}")
    return warnings


def run_generation_job(job: dict, docker_client, languages: dict) -> dict:
    try:
        tests = generate_inputs(job, docker_client, languages)
        warnings = []
        validator = job["generator"].get("validator_code")
        if validator:
            warnings.extend(validate_inputs(validator, tests, docker_client, languages))
        run_solution_on_inputs(job["reference"], tests, job["problem"], docker_client, languages)
        warning = "Output do lời giải mẫu chạy trong sandbox; testcase tự sinh cần được xem lại trước khi áp dụng."
        if warnings:
            warning += " Validator: " + " | ".join(warnings[:10])
        if job.get("brute") and job["request"]["groups"].get("small", 0):
            try:
                run_solution_on_inputs(job["brute"], tests, job["problem"], docker_client, languages, only_group="small")
                mismatches = [index + 1 for index, test in enumerate(tests)
                              if test["group"] == "small" and normalize_output(test["output"].encode()) != normalize_output(test["brute_output"].encode())]
                if mismatches:
                    warning += f" Brute-force lệch lời giải mẫu ở test nhỏ #{mismatches}; cần kiểm tra lời giải hoặc generator."
            except Exception as exc:
                warning += f" Không chạy được brute-force: {str(exc)[:500]}"
            finally:
                for test in tests:
                    test.pop("brute_output", None)
        return {"tests": tests, "warning": warning}
    except Exception as exc:
        return {"tests": [], "error": str(exc)[:2000] or "Không thể sinh testcase trong sandbox."}


def run_custom(job: dict, docker_client, languages: dict) -> dict:
    language = languages[job["language"]]
    limit = 64 * 1024
    with Sandbox(docker_client, language, 256) as sandbox:
        sandbox.upload({language["source"]: job["code"].encode()})
        started = time.monotonic()
        exit_code, log_bytes = sandbox.compile()
        if exit_code:
            return {"attempt": job["attempt"], "verdict": "CE", "stderr": log_bytes.decode(errors="replace"),
                    "time_ms": int((time.monotonic() - started) * 1000), "memory_kb": 0}
        sandbox.upload({"case.in": job["input"].encode()})
        command = [part.format(java_heap_mb=int(256 * 0.70)) for part in language["run"]]
        started = time.monotonic()
        result = sandbox.execute_test(command, 2, "/tmp/work/case.in", "/tmp/work/case.actual", "/tmp/work/case.err")
        elapsed = int((time.monotonic() - started) * 1000)

        def read(name, size):
            try:
                return read_container_file(sandbox.container, "/tmp/work/" + name, size)
            except RuntimeError:
                return b""

        peak = read("run.memory", 100).strip()
        memory = min(int(peak) // 1024, 2**31 - 1) if peak.isdigit() else 0
        stdout = read("case.actual", limit)
        stderr = read("case.err", limit - len(stdout))
        code = result.exit_code
        if code == 124:
            verdict = "TLE"
        elif memory > 256 * 1024 or (code in (137, 143) and memory >= 256 * 1024 * 0.9):
            verdict = "MLE"
        else:
            verdict = "OK" if code == 0 else "RE"
        return {"attempt": job["attempt"], "verdict": verdict, "time_ms": elapsed, "memory_kb": memory,
                "stdout": stdout.decode(errors="replace"), "stderr": stderr.decode(errors="replace")}


def load_languages() -> dict:
    with LANGUAGES_FILE.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def main():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    backend = Backend()
    docker_client = docker.from_env()
    docker_client.ping()
    languages = load_languages()
    log.info("Judge worker connected to backend at %s; languages=%s", BACKEND_URL, ",".join(languages))
    while True:
        job_id = None
        try:
            job = backend.claim()
            if job is None:
                time.sleep(POLL_INTERVAL_SECONDS)
                continue
            job_id = int(job["job_id"])
            log.info("Claimed %s job %s", job.get("job_type", "submission"), job_id)
            with Heartbeat(backend, job_id):
                if job.get("job_type") == "run":
                    backend.report_run(job_id, run_custom(job, docker_client, languages))
                    continue
                if job.get("job_type") == "generate":
                    result = ({"tests": [], "error": "Không lấy được dữ liệu generation run."}
                              if job.get("invalid") else run_generation_job(job, docker_client, languages))
                    if result.get("error"):
                        backend.fail(job_id, result["error"])
                    else:
                        backend.report_generation(job_id, result)
                else:
                    result = run_job(job, backend, job_id, docker_client, languages)
            if job.get("job_type") == "generate":
                log.info("Finished generation job %s: %s", job_id, "failed" if result.get("error") else "draft ready")
            else:
                backend.report(job_id, result)
                log.info("Finished job %s: %s %.2f%%", job_id, result["verdict"], result["score"])
        except KeyboardInterrupt:
            break
        except Exception as exc:
            log.exception("Judge worker iteration failed")
            if job_id is not None:
                try:
                    backend.fail(job_id, str(exc))
                except Exception:
                    log.exception("Could not report failure for job %s", job_id)
            time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
