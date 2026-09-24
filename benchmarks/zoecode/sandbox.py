"""Explicit Docker-only grading; there is deliberately no host-execution fallback."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import uuid


class SandboxUnavailable(RuntimeError):
    pass


def equivalent(actual, expected):
    """JSON structural equality, numeric equivalence, but never True == 1."""
    if type(expected) in (int, float):
        return (type(actual) is int or type(actual) is float and math.isfinite(actual)) and actual == expected
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(equivalent(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(equivalent(a, e) for a, e in zip(actual, expected))
    return actual == expected


def bounded_run(argv, *, data=b"", timeout=15, max_output=65536):
    """Drain pipes without buffering unlimited output or writing unbounded logs."""
    process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, shell=False)
    output = bytearray()
    overflow = threading.Event()

    def drain():
        while True:
            chunk = process.stdout.read(4096)
            if not chunk:
                break
            room = max_output - len(output)
            output.extend(chunk[:max(0, room)])
            if len(chunk) > room:
                overflow.set()
                process.kill()
                break

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    timed_out = False
    try:
        # All benchmark requests are smaller than the pipe buffer.
        try:
            process.stdin.write(data)
            process.stdin.close()
        except BrokenPipeError:
            pass
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        process.wait(timeout=5)
    finally:
        reader.join(timeout=5)
        if not reader.is_alive():
            process.stdout.close()
        process.stdin.close()
    return {"returncode": process.returncode, "output": bytes(output),
            "timed_out": timed_out, "output_limit": overflow.is_set()}


class DockerGrader:
    def __init__(self, image_id: str):
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
            raise ValueError("grader_requires_immutable_local_image_id")
        self.image_id = image_id
        self.docker = shutil.which("docker")
        self.worker = Path(__file__).with_name("worker.py").resolve()

    def command(self, directory: Path, name: str):
        directory = directory.resolve()
        if any("," in str(path) or "\n" in str(path) for path in (directory, self.worker)):
            raise ValueError("invalid_docker_mount_path")
        return [
            self.docker, "run", "--rm", "--pull=never", "--name", name,
            "--network=none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--user=65534:65534",
            "--pids-limit=32", "--memory=128m", "--memory-swap=128m", "--cpus=1",
            "--ulimit", "nofile=64:64", "--log-driver=none", "--no-healthcheck",
            "--mount", f"type=bind,src={directory},dst=/candidate,readonly",
            "--mount", f"type=bind,src={self.worker},dst=/worker.py,readonly",
            "--workdir=/candidate", "--entrypoint=python", "-i", self.image_id,
            "-I", "-S", "-B", "/worker.py",
        ]

    def preflight(self):
        if not self.docker:
            raise SandboxUnavailable("docker_unavailable_no_host_fallback")
        result = bounded_run([self.docker, "image", "inspect", "--format", "{{.Id}}", self.image_id])
        if (result["timed_out"] or result["output_limit"] or result["returncode"] != 0
                or result["output"].decode(errors="replace").strip() != self.image_id):
            raise SandboxUnavailable("pinned_local_grader_image_unavailable")
        # A known, trusted canary tests image/worker/permissions before model calls.
        test = {"cases": [{"args": [7], "expected": {"value": 7}}]}
        if not self.grade("def solve(value):\n    return value\n", test)["passed"]:
            raise SandboxUnavailable("grader_canary_failed")

    def grade(self, content: str, task: dict):
        if not self.docker:
            raise SandboxUnavailable("docker_unavailable_no_host_fallback")
        name = "zoecode-eval-" + uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix="zoecode-grade-") as temporary:
            directory = Path(temporary)
            directory.chmod(0o755)
            candidate = directory / "solution.py"
            candidate.write_text(content, encoding="utf-8")
            candidate.chmod(0o644)
            # Deliberately exclude expected outputs from the container request.
            inputs = [{"args": case["args"]} for case in task["cases"]]
            data = json.dumps(inputs).encode()
            if len(data) > 4096:
                raise ValueError("grader_input_too_large")
            try:
                result = bounded_run(self.command(directory, name), data=data)
            finally:
                # Also remove a daemon-side container if the CLI was killed.
                cleanup = bounded_run([self.docker, "rm", "-f", name], timeout=5)
                if (cleanup["timed_out"] or cleanup["output_limit"]
                        or cleanup["returncode"] != 0 and b"No such container" not in cleanup["output"]):
                    raise SandboxUnavailable("grader_cleanup_unconfirmed")
        if result["returncode"] in (125, 126, 127):
            raise SandboxUnavailable("grader_runtime_failure")
        reason = "incorrect_output"
        observed = None
        if result["timed_out"]:
            reason = "time_limit"
        elif result["output_limit"]:
            reason = "output_limit"
        elif result["returncode"] == 0:
            try:
                observed = json.loads(result["output"])
            except (ValueError, UnicodeDecodeError, RecursionError):
                reason = "invalid_worker_output"
        expected = [{"outcome": case["expected"], "inputs_unchanged": True} for case in task["cases"]]
        passed = equivalent(observed, expected)
        return {"passed": passed, "reason": "passed" if passed else reason,
                "case_count": len(task["cases"])}
