"""Bounded trusted-test execution and tamper-evident validation receipts for ZoeOS.

This component deliberately has a narrow execution authority: it may invoke the
current Python interpreter on already-existing, policy-allowed regular test files.
It never accepts a shell command, interpreter override, or command fragment from a
manifest, model, proposal, or user-controlled plan. It does not edit source,
stage/push, merge, or promote releases.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping

from .safe_step_orchestrator import verify_safe_step_package
from .project_state_snapshot import ProjectStateSnapshot

POLICY_FILE = "VALIDATION_EXECUTION_POLICY.json"
POLICY_SCHEMA = "zoeos.validation-execution-policy.v1"
RECEIPT_SCHEMA = "zoeos.validation-execution-receipt.v1"
COMPONENT_VERSION = "0.32.0"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ValidationExecutionError(ValueError):
    """Raised when bounded validation cannot be proven safe/current."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _fingerprint(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_sha(name: str, value: Any, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValidationExecutionError(f"invalid_{name}")
    return value


def _load_policy(root: Path) -> tuple[dict[str, Any], str]:
    path = root / POLICY_FILE
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationExecutionError("validation_execution_policy_invalid") from exc
    if not isinstance(policy, dict) or policy.get("schema") != POLICY_SCHEMA:
        raise ValidationExecutionError("validation_execution_policy_schema_mismatch")
    if policy.get("mode") != "bounded_test_execution_only" or policy.get("shell") is not False:
        raise ValidationExecutionError("validation_execution_policy_mode_invalid")
    if policy.get("runner") != "current_python_interpreter":
        raise ValidationExecutionError("validation_execution_runner_must_be_current_python")
    max_tests = policy.get("max_tests_per_run")
    timeout = policy.get("per_test_timeout_seconds")
    if type(max_tests) is not int or not 1 <= max_tests <= 64:
        raise ValidationExecutionError("validation_execution_test_limit_invalid")
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValidationExecutionError("validation_execution_timeout_invalid")
    output_limit = policy.get("max_output_bytes_per_stream")
    if type(output_limit) is not int or not 1024 <= output_limit <= 16 * 1024 * 1024:
        raise ValidationExecutionError("validation_execution_output_limit_invalid")
    if policy.get("process_cleanup") != "posix_process_group":
        raise ValidationExecutionError("validation_execution_process_cleanup_required")
    if policy.get("allowed_test_prefix") != "tests/" or policy.get("allowed_test_name_pattern") != "smoke_test_v*.py":
        raise ValidationExecutionError("validation_execution_test_scope_invalid")
    if not isinstance(policy.get("version"), str) or not policy["version"]:
        raise ValidationExecutionError("validation_execution_policy_version_invalid")
    if policy.get("require_regular_files") is not True or policy.get("reject_symlinks") is not True:
        raise ValidationExecutionError("validation_execution_path_guards_required")
    authority = policy.get("authority")
    required = {
        "may_execute_declared_tests": True,
        "may_execute_arbitrary_commands": False,
        "may_use_shell": False,
        "may_edit_source": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }
    if authority != required or any(type(value) is not bool for value in authority.values()):
        raise ValidationExecutionError("validation_execution_authority_invalid")
    receipt = policy.get("receipt")
    if not isinstance(receipt, dict) or not all(receipt.get(key) is True for key in (
        "bind_source_revision", "bind_test_file_sha256", "record_exit_code",
        "record_timeout", "record_stdout_sha256", "record_stderr_sha256",
    )):
        raise ValidationExecutionError("validation_execution_receipt_contract_invalid")
    return policy, _fingerprint(policy)


def _normalise_tests(policy: Mapping[str, Any], tests: Iterable[str]) -> list[str]:
    if isinstance(tests, (str, bytes)):
        raise ValidationExecutionError("test_paths_must_be_iterable")
    values = list(tests)
    if not values or len(values) > int(policy["max_tests_per_run"]):
        raise ValidationExecutionError("test_count_invalid")
    if not all(isinstance(item, str) for item in values):
        raise ValidationExecutionError("test_path_must_be_string")
    if len(set(values)) != len(values):
        raise ValidationExecutionError("duplicate_test_path")
    return sorted(values)


def _resolve_test(root: Path, policy: Mapping[str, Any], raw: str) -> Path:
    if not isinstance(raw, str) or not raw or raw != raw.strip() or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise ValidationExecutionError("invalid_test_path")
    rel = PurePosixPath(raw)
    if rel.is_absolute() or any(part in ("", ".", "..") for part in raw.split("/")):
        raise ValidationExecutionError("test_path_escape")
    prefix = str(policy.get("allowed_test_prefix") or "")
    pattern = str(policy.get("allowed_test_name_pattern") or "")
    if not prefix or not raw.startswith(prefix) or not fnmatch.fnmatch(rel.name, pattern):
        raise ValidationExecutionError("test_path_not_policy_allowed")
    path = root
    for part in rel.parts:
        path = path / part
        if path.is_symlink():
            raise ValidationExecutionError("test_symlink_rejected")
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValidationExecutionError("test_path_unavailable") from exc
    if not resolved.is_file() or resolved.suffix != ".py":
        raise ValidationExecutionError("test_must_be_regular_python_file")
    return resolved


def _sanitised_env(root: Path, policy: Mapping[str, Any], temporary_home: str) -> dict[str, str]:
    env_policy = policy.get("environment")
    if not isinstance(env_policy, dict) or env_policy.get("inherit") is not False:
        raise ValidationExecutionError("validation_execution_environment_policy_invalid")
    allowed = env_policy.get("allow")
    forced = env_policy.get("force")
    if not isinstance(allowed, list) or not all(isinstance(x, str) for x in allowed):
        raise ValidationExecutionError("validation_execution_environment_allow_invalid")
    if not isinstance(forced, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                               for k, v in forced.items()):
        raise ValidationExecutionError("validation_execution_environment_force_invalid")
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env.update(forced)
    env["HOME"] = temporary_home
    env["TMPDIR"] = temporary_home
    env["PYTHONPATH"] = str(root)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _kill_group(pid: int) -> bool:
    try:
        os.killpg(pid, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return False


def _run_test(root: Path, path: Path, env: Mapping[str, str], policy: Mapping[str, Any]) -> dict[str, Any]:
    """Stream bounded output; stop the entire POSIX group on every exit path.

    Trusted tests must not detach from the group. This is lifecycle management,
    not isolation from hostile code. Unsupported hosts fail before launching.
    """
    if os.name != "posix":
        raise ValidationExecutionError("bounded_process_cleanup_requires_posix")
    started = time.monotonic()
    deadline = started + policy["per_test_timeout_seconds"]
    limit = policy["max_output_bytes_per_stream"]
    hashes = {name: hashlib.sha256() for name in ("stdout", "stderr")}
    sizes = {name: 0 for name in hashes}
    timed_out = exceeded = descendants = False
    proc = None
    with selectors.DefaultSelector() as selector:
        try:
            proc = subprocess.Popen(
                [sys.executable, str(path)], cwd=root, env=dict(env), shell=False,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                start_new_session=True,
            )
            for name in hashes:
                stream = getattr(proc, name)
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, name)
            while selector.get_map() or proc.poll() is None:
                if time.monotonic() >= deadline:
                    timed_out = True
                    break
                if proc.poll() is not None:
                    # A successful parent must not leave background work behind.
                    descendants = _kill_group(proc.pid) or descendants
                for key, _ in selector.select(min(0.05, max(0, deadline - time.monotonic()))):
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    name = key.data
                    remaining = limit - sizes[name]
                    hashes[name].update(chunk[:remaining])
                    sizes[name] += min(len(chunk), remaining)
                    if len(chunk) > remaining:
                        exceeded = True
                        break
                if exceeded:
                    break
                if not selector.get_map() and proc.poll() is None:
                    # A closed pipe is not evidence that the process exited.
                    time.sleep(min(0.01, max(0, deadline - time.monotonic())))
            exit_code = None if timed_out else proc.poll()
            if exit_code is not None:
                descendants = _kill_group(proc.pid) or descendants
        finally:
            if proc is not None:
                # Includes timeouts, output overflow, Python exceptions and interrupts.
                _kill_group(proc.pid)
                proc.wait(timeout=2)
                for name in hashes:
                    stream = getattr(proc, name)
                    if stream is not None:
                        stream.close()
    return {
        "exit_code": exit_code,
        "timed_out": timed_out,
        "elapsed_ms": max(0, int((time.monotonic() - started) * 1000)),
        "stdout_sha256": hashes["stdout"].hexdigest(),
        "stderr_sha256": hashes["stderr"].hexdigest(),
        "stdout_bytes": sizes["stdout"], "stderr_bytes": sizes["stderr"],
        "output_limit_exceeded": exceeded,
        "output_complete": not timed_out and not exceeded,
        "descendants_terminated": descendants,
    }


def execute_declared_tests(
    project_root: str | Path,
    *,
    source_revision: str,
    package_fingerprint_sha256: str,
    candidate_artifact_sha256: str,
    test_paths: Iterable[str],
    expected_test_sha256: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Execute only policy-allowed trusted Python tests and return a sealed receipt.

    `source_revision`, package fingerprint, and candidate artifact digest are
    retained by the trusted caller. They are evidence bindings, not inferred from
    untrusted test output.
    """
    root = Path(project_root).resolve(strict=True)
    source_revision = _require_sha("source_revision", source_revision, _SHA40)
    package_fingerprint = _require_sha("package_fingerprint_sha256", package_fingerprint_sha256, _SHA256)
    artifact_digest = _require_sha("candidate_artifact_sha256", candidate_artifact_sha256, _SHA256)
    policy, policy_fingerprint = _load_policy(root)
    tests = _normalise_tests(policy, test_paths)
    if os.name != "posix":
        raise ValidationExecutionError("bounded_process_cleanup_requires_posix")
    pinned = {name: _sha256_bytes(_resolve_test(root, policy, name).read_bytes()) for name in tests}
    if expected_test_sha256 is not None and dict(expected_test_sha256) != pinned:
        raise ValidationExecutionError("declared_test_snapshot_drift")

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="zoeos-validation-") as temporary_home:
        env = _sanitised_env(root, policy, temporary_home)
        for name in tests:
            # Re-resolve and compare against the initial/approved bytes before EACH
            # launch, including changes made by an earlier test in the same run.
            path = _resolve_test(root, policy, name)
            if _sha256_bytes(path.read_bytes()) != pinned[name]:
                raise ValidationExecutionError("declared_test_snapshot_drift:" + name)
            if _load_policy(root)[1] != policy_fingerprint:
                raise ValidationExecutionError("execution_policy_drift")
            outcome = _run_test(root, path, env, policy)
            try:
                after_sha = _sha256_bytes(_resolve_test(root, policy, name).read_bytes())
            except (OSError, ValidationExecutionError):
                after_sha = None
            unchanged = pinned[name] == after_sha
            passed = (outcome["exit_code"] == 0 and not outcome["timed_out"]
                      and not outcome["output_limit_exceeded"]
                      and not outcome["descendants_terminated"] and unchanged)
            results.append({"test_path": name, "test_sha256": pinned[name],
                            "test_sha256_after": after_sha,
                            "file_unchanged_during_execution": unchanged,
                            **outcome, "passed": passed})

    material: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "component_version": COMPONENT_VERSION,
        "mode": "bounded_test_execution_only",
        "source_revision": source_revision,
        "package_fingerprint_sha256": package_fingerprint,
        "candidate_artifact_sha256": artifact_digest,
        "policy_version": str(policy["version"]),
        "policy_fingerprint_sha256": policy_fingerprint,
        "runner": {"kind": "current_python_interpreter", "shell": False},
        "tests": results,
        "all_passed": bool(results) and all(item["passed"] for item in results),
        "authority": dict(policy["authority"]),
    }
    material["fingerprint_sha256"] = _fingerprint(material)
    return material


def verify_validation_receipt(
    project_root: str | Path,
    receipt: Mapping[str, Any],
    *,
    expected_source_revision: str,
    expected_package_fingerprint_sha256: str,
    expected_candidate_artifact_sha256: str,
    expected_test_paths: Iterable[str],
) -> dict[str, Any]:
    """Validate receipt integrity and current test-file identity without rerunning tests."""
    root = Path(project_root).resolve(strict=True)
    policy, policy_fingerprint = _load_policy(root)
    expected_revision = _require_sha("source_revision", expected_source_revision, _SHA40)
    expected_package = _require_sha("package_fingerprint_sha256", expected_package_fingerprint_sha256, _SHA256)
    expected_artifact = _require_sha("candidate_artifact_sha256", expected_candidate_artifact_sha256, _SHA256)
    tests = _normalise_tests(policy, expected_test_paths)
    try:
        supplied = json.loads(_canonical(receipt))
    except (TypeError, ValueError, OverflowError):
        supplied = {}
    if not isinstance(supplied, dict):
        supplied = {}
    blockers: list[str] = []
    claimed = supplied.pop("fingerprint_sha256", None)
    actual = _fingerprint(supplied)
    if claimed != actual:
        blockers.append("receipt_fingerprint_mismatch")
    if supplied.get("schema") != RECEIPT_SCHEMA or supplied.get("mode") != "bounded_test_execution_only":
        blockers.append("receipt_schema_or_mode_mismatch")
    if supplied.get("component_version") != COMPONENT_VERSION or supplied.get("policy_version") != policy["version"]:
        blockers.append("receipt_version_mismatch")
    if supplied.get("runner") != {"kind": "current_python_interpreter", "shell": False} or (supplied.get("runner") or {}).get("shell") is not False:
        blockers.append("receipt_runner_mismatch")
    if supplied.get("source_revision") != expected_revision:
        blockers.append("source_revision_mismatch")
    if supplied.get("package_fingerprint_sha256") != expected_package:
        blockers.append("package_fingerprint_mismatch")
    if supplied.get("candidate_artifact_sha256") != expected_artifact:
        blockers.append("candidate_artifact_mismatch")
    if supplied.get("policy_fingerprint_sha256") != policy_fingerprint:
        blockers.append("execution_policy_drift")
    if supplied.get("authority") != policy.get("authority") or not isinstance(supplied.get("authority"), dict) or any(type(v) is not bool for v in supplied.get("authority", {}).values()):
        blockers.append("receipt_authority_mismatch")
    items = supplied.get("tests")
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items) or [item.get("test_path") for item in items] != tests:
        blockers.append("receipt_test_set_mismatch")
        items = []
    for item in items:
        if not isinstance(item, dict):
            blockers.append("receipt_test_entry_invalid")
            continue
        name = item["test_path"]
        if any(not isinstance(item.get(key), str) or not _SHA256.fullmatch(item[key])
               for key in ("test_sha256", "test_sha256_after", "stdout_sha256", "stderr_sha256")):
            blockers.append("receipt_test_digest_invalid:" + name)
        if type(item.get("exit_code")) is not int or type(item.get("elapsed_ms")) is not int or item.get("elapsed_ms", -1) < 0:
            blockers.append("receipt_test_number_invalid:" + name)
        if any(type(item.get(key)) is not int or not 0 <= item[key] <= policy["max_output_bytes_per_stream"]
               for key in ("stdout_bytes", "stderr_bytes")):
            blockers.append("receipt_output_count_invalid:" + name)
        if item.get("output_complete") is not True or item.get("output_limit_exceeded") is not False or item.get("descendants_terminated") is not False:
            blockers.append("receipt_execution_incomplete:" + name)
        try:
            path = _resolve_test(root, policy, item.get("test_path"))
            current_sha = _sha256_bytes(path.read_bytes())
        except (OSError, ValidationExecutionError):
            blockers.append("current_test_unavailable:" + str(item.get("test_path")))
            continue
        if item.get("test_sha256") != current_sha or item.get("test_sha256_after") != current_sha:
            blockers.append("test_source_drift:" + item["test_path"])
        if item.get("file_unchanged_during_execution") is not True:
            blockers.append("test_changed_during_execution:" + item["test_path"])
        if item.get("timed_out") is not False or item.get("exit_code") != 0 or item.get("passed") is not True:
            blockers.append("test_did_not_pass:" + item["test_path"])
    if supplied.get("all_passed") is not True:
        blockers.append("receipt_not_all_passed")
    return {
        "ok": not blockers,
        "blockers": sorted(set(blockers)),
        "receipt_fingerprint_sha256": claimed,
        "source_revision": expected_revision,
        "package_fingerprint_sha256": expected_package,
        "candidate_artifact_sha256": expected_artifact,
        "test_paths": tests,
        "tests_executed": bool(items),
        "authority": dict(policy["authority"]),
    }


def execute_safe_step_validation(
    project_root: str | Path,
    package: Mapping[str, Any],
    *,
    current_repository_commit_sha: str,
    expected_package_fingerprint_sha256: str,
    candidate_artifact_sha256: str,
) -> dict[str, Any]:
    """Revalidate a Safe-Step package, then execute exactly its declared test paths."""
    package_verification = verify_safe_step_package(
        project_root,
        package,
        current_repository_commit_sha=current_repository_commit_sha,
        expected_fingerprint_sha256=expected_package_fingerprint_sha256,
    )
    if package_verification.get("ok") is not True:
        raise ValidationExecutionError("safe_step_package_revalidation_failed")
    validation_plan = package.get("validation_plan")
    if not isinstance(validation_plan, Mapping):
        raise ValidationExecutionError("safe_step_validation_plan_missing")
    tests = validation_plan.get("test_paths")
    if not isinstance(tests, list) or not tests:
        raise ValidationExecutionError("safe_step_declared_tests_missing")
    snapshot_files = (((package.get("evidence") or {}).get("source_snapshot") or {}).get("files") or {})
    if not isinstance(snapshot_files, Mapping):
        raise ValidationExecutionError("safe_step_source_snapshot_missing")
    policy, _ = _load_policy(Path(project_root).resolve(strict=True))
    policy_entry = snapshot_files.get(POLICY_FILE)
    if not isinstance(policy_entry, Mapping) or policy_entry.get("sha256") != _sha256_bytes((Path(project_root) / POLICY_FILE).read_bytes()):
        raise ValidationExecutionError("execution_policy_not_bound_to_safe_step_snapshot")
    for name in tests:
        path = _resolve_test(Path(project_root).resolve(strict=True), policy, name)
        entry = snapshot_files.get(name)
        if not isinstance(entry, Mapping) or entry.get("sha256") != _sha256_bytes(path.read_bytes()):
            raise ValidationExecutionError("declared_test_not_bound_to_safe_step_snapshot:" + str(name))
    receipt = execute_declared_tests(
        project_root,
        source_revision=current_repository_commit_sha,
        package_fingerprint_sha256=expected_package_fingerprint_sha256,
        candidate_artifact_sha256=candidate_artifact_sha256,
        test_paths=tests,
        expected_test_sha256={name: snapshot_files[name]["sha256"] for name in tests},
    )
    verification = verify_validation_receipt(
        project_root,
        receipt,
        expected_source_revision=current_repository_commit_sha,
        expected_package_fingerprint_sha256=expected_package_fingerprint_sha256,
        expected_candidate_artifact_sha256=candidate_artifact_sha256,
        expected_test_paths=tests,
    )
    # A test can mutate source or policy without editing its own file. Preserve
    # the original package check and independently check the full state afterward.
    try:
        post_verification = verify_safe_step_package(
            project_root, package, current_repository_commit_sha=current_repository_commit_sha,
            expected_fingerprint_sha256=expected_package_fingerprint_sha256,
        )
        snapshot_unchanged = ProjectStateSnapshot(Path(project_root)).compare(package["evidence"]["source_snapshot"]).ok
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        post_verification = {"ok": False, "blockers": ["post_execution_evidence_unavailable"]}
        snapshot_unchanged = False
    return {
        "package_verification": package_verification,
        "post_execution_package_verification": post_verification,
        "source_snapshot_unchanged": snapshot_unchanged,
        "receipt": receipt,
        "receipt_verification": verification,
        "ok": receipt["all_passed"] is True and verification["ok"] is True and post_verification["ok"] is True and snapshot_unchanged,
    }
