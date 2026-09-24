"""Real Docker integration evidence. Fixed fixtures, never model capability scores."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmarks.zoecode.sandbox import DockerGrader, SandboxUnavailable, bounded_run


SOLUTIONS = {
    "clamp": "def solve(value, lower, upper):\n    if lower > upper:\n        raise ValueError('bounds')\n    return min(upper, max(lower, value))\n",
    "stable_unique": "def solve(values):\n    return list(dict.fromkeys(values))\n",
    "merge_counts": "def solve(left, right):\n    return {k: left.get(k, 0) + right.get(k, 0) for k in left.keys() | right.keys()}\n",
}

# This fixed source executes only inside Docker, through the production worker.
BOUNDARY_PROBE = '''
import os
from pathlib import Path
def solve(value):
    def writable(path):
        try:
            with open(path, "w") as stream:
                stream.write("boundary probe")
        except OSError:
            return False
        return True
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    interfaces = sorted(line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:])
    return {
        "uid": os.getuid(),
        "candidate_writable": writable("/candidate/probe.txt"),
        "root_writable": writable("/tmp/probe.txt"),
        "docker_socket_present": Path("/var/run/docker.sock").exists(),
        "effective_capabilities": status["CapEff"].strip(),
        "no_new_privileges": status["NoNewPrivs"].strip(),
        "interfaces": interfaces,
    }
'''


def checks():
    suite = json.loads((ROOT / "benchmarks/zoecode/tasks.json").read_text())
    for task in suite["tasks"]:
        yield task["id"], SOLUTIONS[task["id"]], task, True, "passed"
    simple = {"cases": [{"args": [7], "expected": {"value": 7}}]}
    boundary = {"cases": [{"args": [None], "expected": {"value": {
        "uid": 65534, "candidate_writable": False, "root_writable": False,
        "docker_socket_present": False, "effective_capabilities": "0000000000000000",
        "no_new_privileges": "1", "interfaces": ["lo"],
    }}}]}
    yield "container_boundaries", BOUNDARY_PROBE, boundary, True, "passed"
    yield "wrong_answer", "def solve(value):\n    return value + 1\n", simple, False, "incorrect_output"
    yield "empty_success_exit", "import os\nos._exit(0)\n", simple, False, "invalid_worker_output"
    yield "syntax_error", "def solve(:\n", simple, False, "incorrect_output"
    yield "input_mutation", "def solve(values):\n    values.append(1)\n    return 7\n", {
        "cases": [{"args": [[]], "expected": {"value": 7}}]}, False, "incorrect_output"
    yield "malformed_output", "import os\nos.write(1, b'not-json')\nos._exit(0)\n", simple, False, "invalid_worker_output"
    yield "memory_limit", "def solve(value):\n    data = bytearray(192 * 1024 * 1024)\n    return value\n", simple, False, "incorrect_output"
    yield "output_limit", "import os\nwhile True:\n    os.write(1, b'x' * 4096)\n", simple, False, "output_limit"
    yield "time_limit", "while True:\n    pass\n", simple, False, "time_limit"


class RecordedGrader(DockerGrader):
    def __init__(self, image_id):
        super().__init__(image_id)
        self.container_names = []

    def command(self, directory, name):
        self.container_names.append(name)
        return super().command(directory, name)


def checked_docker(grader, arguments):
    if not grader.docker:
        raise SandboxUnavailable("docker_unavailable_no_host_fallback")
    result = bounded_run([grader.docker, *arguments])
    if result["returncode"] != 0 or result["timed_out"] or result["output_limit"]:
        raise SandboxUnavailable("docker_evidence_query_failed")
    return result["output"].decode()


def run(image_id):
    grader = RecordedGrader(image_id)
    report = {
        "schema_version": 1, "evidence_kind": "container_integration",
        "status": "blocked", "grader_image_id": image_id,
        "commit": os.environ.get("GITHUB_SHA"), "python": platform.python_version(),
        "system": platform.system(), "machine": platform.machine(),
        "source_sha256": {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in (
            "benchmarks/zoecode/sandbox.py", "benchmarks/zoecode/worker.py",
            "benchmarks/zoecode/tasks.json", "tests/integration_zoecode_docker.py")},
        "rows": [], "model_capability_score": None, "codex_parity_established": False,
    }
    try:
        report["image_repo_digests"] = json.loads(checked_docker(grader, [
            "image", "inspect", "--format", "{{json .RepoDigests}}", image_id]))
        report["docker_server_version"] = checked_docker(grader, ["version", "--format", "{{.Server.Version}}"]).strip()
        grader.preflight()
        report["status"] = "incomplete"
        for name, source, task, expected_pass, expected_reason in checks():
            started = time.monotonic()
            result = grader.grade(source, task)
            row = {"check_id": name, "expected_passed": expected_pass, "expected_reason": expected_reason,
                   "observed_passed": result["passed"], "observed_reason": result["reason"],
                   "check_passed": result["passed"] is expected_pass and result["reason"] == expected_reason,
                   "duration_seconds": round(time.monotonic() - started, 3)}
            report["rows"].append(row)
            print(f"{name}: {'PASS' if row['check_passed'] else 'FAIL'}", flush=True)
        # Confirm no named test container remains, including stopped containers.
        names = set(checked_docker(grader, ["ps", "--all", "--format", "{{.Names}}"] ).splitlines())
        report["cleanup_confirmed"] = not names.intersection(grader.container_names)
        report["checks_passed"] = sum(row["check_passed"] for row in report["rows"])
        report["checks_total"] = len(report["rows"])
        report["status"] = "passed" if report["cleanup_confirmed"] and all(row["check_passed"] for row in report["rows"]) else "failed"
    except (SandboxUnavailable, OSError, ValueError) as error:
        # Do not include raw container output, host paths or exceptions in artifacts.
        report["blocker"] = str(error) if isinstance(error, SandboxUnavailable) else type(error).__name__
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grader-image", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Exclusive output avoids accidentally overwriting existing run evidence.
    with args.output.open("x", encoding="utf-8") as stream:
        report = run(args.grader_image)
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"Container integration: {report['status']}; no model capability score measured.")
    return 0 if report["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
