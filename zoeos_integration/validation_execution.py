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
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping

from .safe_step_orchestrator import verify_safe_step_package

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
    if policy.get("require_regular_files") is not True or policy.get("reject_symlinks") is not True:
        raise ValidationExecutionError("validation_execution_path_guards_required")
    authority = policy.get("authority")
    required = {
        "may_execute_declared_tests": True,
        "max_execute_arbitrary_commands": False,
        "may_use_shell": False,
        "may_edit_source": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }
    if authority != required:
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
    if not raw or raw != raw.strip() or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise ValidationExecutionError("invalid_test_path")
    rel = PurePosixPath(raw)
    if rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts):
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
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(root) + (os.pathsep + existing if existing else "")
    return env


def execute_declared_tests(
    project_root: str | Path,
    *,
    source_revision: str,
    package_fingerprint_sha256: str,
    candidate_artifact_sha256: str,
    test_paths: Iterable[str],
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
    resolved = [(name, _resolve_test(root, policy, name)) for name in tests]

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="zoeos-validation-") as temporary_home:
        env = _sanitised_env(root, policy, temporary_home)
        for name, path in resolved:
            before = path.read_bytes()
            before_sha = _sha256_bytes(before)
            started = time.monotonic()
            timed_out = False
            exit_code: int | None
            stdout = b""
            stderr = b""
            try:
                completed = subprocess.run(
                    [sys.executable, str(path)],
                    cwd=root,
                    env=env,
                    shell=False,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=int(policy["per_test_timeout_seconds"]),
                    check=False,
                )
                exit_code = int(completed.returncode)
                stdout = completed.stdout or b""
                stderr = completed.stderr or b""
            except subprocess.TimeoutExpired as exc:
                timed_out = True
                exit_code = None
                stdout = exc.stdout or b""
                stderr = exc.stderr or b""
            elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
            after_sha = _sha256_bytes(path.read_bytes())
            file_unchanged = before_sha == after_sha
            passed = exit_code == 0 and not timed_out and file_unchanged
            results.append({
                "test_path": name,
                "test_sha256": before_sha,
                "test_sha256_after": after_sha,
                "file_unchanged_during_execution": file_unchanged,
                "exit_code": exit_code,
                "timed_out": timed_out,
                "elapsed_ms": elapsed_ms,
                "stdout_sha256": _sha256_bytes(stdout),
                "stderr_sha256": _sha256_bytes(stderr),
                "passed": passed,
            })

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
    supplied = json.loads(_canonical(receipt))
    blockers: list[str] = []
    claimed = supplied.pop("fingerprint_sha256", None)
    actual = _fingerprint(supplied)
    if claimed != actual:
        blockers.append("receipt_fingerprint_mismatch")
    if supplied.get("schema") != RECEIPT_SCHEMA or supplied.get("mode") != "bounded_test_execution_only":
        blockers.append("receipt_schema_or_mode_mismatch")
    if supplied.get("source_revision") != expected_revision:
        blockers.append("source_revision_mismatch")
    if supplied.get("package_fingerprint_sha256") != expected_package:
        blockers.append("package_fingerprint_mismatch")
    if supplied.get("candidate_artifact_sha256") != expected_artifact:
        blockers.append("candidate_artifact_mismatch")
    if supplied.get("policy_fingerprint_sha256") != policy_fingerprint:
        blockers.append("execution_policy_drift")
    if supplied.get("authority") != policy.get("authority"):
        blockers.append("receipt_authority_mismatch")
    items = supplied.get("tests")
    if not isinstance(items, list) or [item.get("test_path") for item in items if isinstance(item, dict)] != tests:
        blockers.append("receipt_test_set_mismatch")
        items = []
    for item in items:
        if not isinstance(item, dict):
            blockers.append("receipt_test_entry_invalid")
            continue
        try:
            path = _resolve_test(root, policy, item.get("test_path"))
            current_sha = _sha256_bytes(path.read_bytes())
        except (OSError, ValidationExecutionError):
            blockers.append("current_test_unavailable:" + str(item.get("test_path")))
            continue
        if item.get("test_sha256") != current_sha or item.get("test_sha256_after") != current_sha:
            blocker\Ë˜\[™
\İÜÛİ\˜ÙWÙšYˆˆ
È][VÈ\İÜ]—JBˆYˆ][K™Ù]
™š[Wİ[˜Ú[™ÙYÙ\š[™×Ù^Xİ][ÛˆŠH\È›İYN‚ˆ›ØÚÙ\œË˜\[™
\İØÚ[™ÙYÙ\š[™×Ù^Xİ][Ûˆˆ
È][VÈ\İÜ]—JBˆYˆ][K™Ù]
[YYÛİ]ŠH\È›İ˜[ÙHÜˆ][K™Ù]
™^]ØÛÙHŠHOHÜˆ][K™Ù]
œ\ÜÙYŠH\È›İYN‚ˆ›ØÚÙ\œË˜\[™
\İÙYÛ›İÜ\ÜÎˆˆ
È][VÈ\İÜ]—JBˆYˆİ\YY™Ù]
˜[Ü\ÜÙYŠH\È›İYN‚ˆ›ØÚÙ\œË˜\[™
œ™XÙZ\Û›İØ[Ü\ÜÙYŠBˆ™]\›ˆÂˆ›ÚÈˆ›İ›ØÚÙ\œËˆ˜›ØÚÙ\œÈˆÛÜY
Ù]
›ØÚÙ\œÊJKˆœ™XÙZ\Ùš[™Ù\œš[ÜÚLMˆˆÛZ[YYˆœÛİ\˜ÙWÜ™]š\Ú[Ûˆˆ^XİYÜ™]š\Ú[Û‹ˆœXÚØYÙWÙš[™Ù\œš[ÜÚLMˆˆ^XİYÜXÚØYÙKˆ˜Ø[™Y]WØ\Y˜XİÜÚLMˆˆ^XİYØ\Y˜Xİˆ\İÜ]Èˆ\İËˆ\İ×Ù^Xİ]Yˆ›ÛÛ
][\ÊKˆ˜]]Üš]HˆXİ
ÛXŞVÈ˜]]Üš]H—JKˆB‚‚™Yˆ^Xİ]WÜØY™WÜİ\İ˜[Y][ÛŠˆ›Ú™XİÜ›Ûİˆİˆ]ˆXÚØYÙNˆX\[™ÖÜİ‹[WKˆ
‹ˆİ\œ™[Ü™\ÜÚ]ÜWØÛÛ[Z]ÜÚNˆİ‹ˆ^XİYÜXÚØYÙWÙš[™Ù\œš[ÜÚLMˆİ‹ˆØ[™Y]WØ\Y˜XİÜÚLMˆİ‹ŠHOˆXİÜİ‹[WN‚ˆˆˆ”™]˜[Y]HHØY™KTİ\XÚØYÙK[ˆ^Xİ]H^XİH]ÈXÛ\™Y\İ]Ëˆˆˆ‚ˆXÚØYÙWİ™\šYšXØ][ÛˆH™\šYWÜØY™WÜİ\ÜXÚØYÙJˆ›Ú™XİÜ›ÛİˆXÚØYÙKˆİ\œ™[Ü™\ÜÚ]ÜWØÛÛ[Z]ÜÚOXİ\œ™[Ü™\ÜÚ]ÜWØÛÛ[Z]ÜÚKˆ^XİYÙš[™Ù\œš[ÜÚLMY^XİYÜXÚØYÙWÙš[™Ù\œš[ÜÚLM‹ˆ
BˆYˆXÚØYÙWİ™\šYšXØ][Û‹™Ù]
›ÚÈŠH\È›İYN‚ˆ˜Z\ÙH˜[Y][Û‘^Xİ][Û‘\œ›ÜŠœØY™WÜİ\ÜXÚØYÙWÜ™]˜[Y][Û—Ù˜Z[YŠBˆ˜[Y][Û—Ü[ˆHXÚØYÙK™Ù]
˜[Y][Û—Ü[ˆŠBˆYˆ›İ\Ú[œİ[˜ÙJ˜[Y][Û—Ü[‹X\[™ÊN‚ˆ˜Z\ÙH˜[Y][Û‘^Xİ][Û‘\œ›ÜŠœØY™WÜİ\İ˜[Y][Û—Ü[—ÛZ\ÜÚ[™ÈŠBˆ\İÈH˜[Y][Û—Ü[‹™Ù]
\İÜ]ÈŠBˆYˆ›İ\Ú[œİ[˜ÙJ\İË\İ
HÜˆ›İ\İÎ‚ˆ˜Z\ÙH˜[Y][Û‘^Xİ][Û‘\œ›ÜŠœØY™WÜİ\ÙXÛ\™Yİ\İ×ÛZ\ÜÚ[™ÈŠBˆÛ˜\ÚİÙš[\ÈH


XÚØYÙK™Ù]
™]šY[˜ÙHŠHÜˆßJK™Ù]
œÛİ\˜ÙWÜÛ˜\ÚİŠHÜˆßJK™Ù]
™š[\ÈŠHÜˆßJBˆYˆ›İ\Ú[œİ[˜ÙJÛ˜\ÚİÙš[\ËX\[™ÊN‚ˆ˜Z\ÙH˜[Y][Û‘^Xİ][Û‘\œ›ÜŠœØY™WÜİ\ÜÛİ\˜ÙWÜÛ˜\ÚİÛZ\ÜÚ[™ÈŠBˆÛXŞKÈHÛØYÜÛXŞJ]
›Ú™XİÜ›Ûİ
Kœ™\ÛÛ™JİšXİUYJJBˆ›Üˆ˜[YH[ˆ\İÎ‚ˆ]HÜ™\ÛÛ™Wİ\İ
]
›Ú™XİÜ›Ûİ
Kœ™\ÛÛ™JİšXİUYJKÛXŞK˜[YJBˆ[HHÛ˜\ÚİÙš[\Ë™Ù]
˜[YJBˆYˆ›İ\Ú[œİ[˜ÙJ[KX\[™ÊHÜˆ[K™Ù]
œÚLMˆŠHOHÜÚLM—Ø]\Ê]œ™XYØ]\Ê
JN‚ˆ˜Z\ÙH˜[Y][Û‘^Xİ][Û‘\œ›ÜŠ™XÛ\™Yİ\İÛ›İØ›İ[™İ×ÜØY™WÜİ\ÜÛ˜\Úİˆˆ
ÈİŠ˜[YJJBˆ™XÙZ\H^Xİ]WÙXÛ\™Yİ\İÊˆ›Ú™XİÜ›ÛİˆÛİ\˜ÙWÜ™]š\Ú[ÛXİ\œ™[Ü™\ÜÚ]ÜWØÛÛ[Z]ÜÚKˆXÚØYÙWÙš[™Ù\œš[ÜÚLMY^XİYÜXÚØYÙWÙš[™Ù\œš[ÜÚLM‹ˆØ[™Y]WØ\Y˜XİÜÚLMXØ[™Y]WØ\Y˜XİÜÚLM‹ˆ\İÜ]Ï]\İËˆ
Bˆ™\šYšXØ][ÛˆH™\šYWİ˜[Y][Û—Ü™XÙZ\
ˆ›Ú™XİÜ›Ûİˆ™XÙZ\ˆ^XİYÜÛİ\˜ÙWÜ™]š\Ú[ÛXİ\œ™[Ü™\ÜÚ]ÜWØÛÛ[Z]ÜÚKˆ^XİYÜXÚØYÙWÙš[™Ù\œš[ÜÚLMY^XİYÜXÚØYÙWÙš[™Ù\œš[ÜÚLM‹ˆ^XİYØØ[™Y]WØ\Y˜XİÜÚLMXØ[™Y]WØ\Y˜XİÜÚLM‹ˆ^XİYİ\İÜ]Ï]\İËˆ
Bˆ™]\›ˆÂˆœXÚØYÙWİ™\šYšXØ][ÛˆˆXÚØYÙWİ™\šYšXØ][Û‹ˆœ™XÙZ\ˆ™XÙZ\ˆœ™XÙZ\İ™\šYšXØ][Ûˆˆ™\šYšXØ][Û‹ˆ›ÚÈˆ™XÙZ\È˜[Ü\ÜÙY—H\ÈYH[™™\šYšXØ][Û–È›ÚÈ—H\ÈYKˆB