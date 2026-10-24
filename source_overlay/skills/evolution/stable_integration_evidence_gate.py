"""Host-only, read-only evidence gate for ZoeOS application integration.

A checksum-valid candidate is NOT an application-tested stable release. This
module binds a separately host-pinned validation matrix to a verified parent
and candidate ZIP, then reports missing/failing gates without granting an
approval, execution, integration, memory-write or promotion capability.

The trusted host must create and independently pin the evidence from real
validation jobs. A digest of attacker-provided claims is not authentication.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping

from .stable_candidate_pinned_preflight import inspect_pinned_candidate

SCHEMA = "zoeos.evolution-integration-evidence-review.v1"
EVIDENCE_SCHEMA = "zoeos.host-app-validation-evidence.v1"
VERSION = "0.1.0"
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")
_MAX_EVIDENCE_BYTES = 8192
_MAX_AGE_SECONDS = 300
_GATE_NAMES = (
    "source_review", "checkout_clean", "python_regressions",
    "integration_tests", "application_smoke", "xcode_build", "remote_ci",
)
_STATES = frozenset(("pass", "fail", "not_run"))
_AUTHORITY = {name: False for name in (
    "may_edit_source", "may_execute_commands", "may_approve",
    "may_self_approve", "may_write_learning", "may_commit", "may_push",
    "may_merge", "may_deploy", "may_promote",
)}
_REQUIRED = frozenset(("schema", "candidate_sha256", "parent_sha256",
                      "repository", "observed_at_utc", "gates"))


class StableIntegrationEvidenceError(ValueError):
    """Host evidence cannot be safely used for release readiness review."""


def _fail(reason: str) -> None:
    raise StableIntegrationEvidenceError("integration_evidence_" + reason)


def canonical_bytes(value: Any) -> bytes:
    """Bounded deterministic bytes for independent host SHA-256 pinning."""
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, OverflowError, RecursionError) as exc:
        raise StableIntegrationEvidenceError("integration_evidence_invalid_json") from exc
    if len(raw) > _MAX_EVIDENCE_BYTES:
        _fail("oversized")
    return raw


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _pin(value: Any, label: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        _fail(label + "_invalid")
    return value


def _timestamp(value: Any) -> datetime:
    if type(value) is not str or _UTC.fullmatch(value) is None:
        _fail("timestamp_invalid")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise StableIntegrationEvidenceError("integration_evidence_timestamp_invalid") from exc
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        _fail("timestamp_invalid")
    return parsed


def review_pinned_integration_evidence(
    candidate_path: Path,
    *,
    expected_candidate_sha256: str,
    parent_path: Path,
    expected_parent_sha256: str,
    host_evidence: Mapping[str, Any],
    independently_expected_evidence_sha256: str,
    expected_repository: str,
    host_now_utc: str,
) -> dict[str, Any]:
    """Prepare non-authorizing readiness report using trusted host observations.

    All evidence statuses are exact strings. Unknown fields, stale observations,
    mismatched target/pins or a changed candidate cause a hard error. `pass`
    only means the trusted host claims it completed that particular validation;
    this function cannot itself authenticate jobs or prove they were run.
    """
    child_pin = _pin(expected_candidate_sha256, "candidate_pin")
    parent_pin = _pin(expected_parent_sha256, "parent_pin")
    evidence_pin = _pin(independently_expected_evidence_sha256, "evidence_pin")
    if type(expected_repository) is not str or not _REPO.fullmatch(expected_repository):
        _fail("repository_invalid")
    owner, repo = expected_repository.split("/")
    if owner in (".", "..") or repo in (".", "..") or repo.endswith(".git"):
        _fail("repository_invalid")
    if not isinstance(host_evidence, Mapping) or type(host_evidence) is not dict:
        _fail("evidence_not_object")
    if set(host_evidence) != _REQUIRED:
        _fail("evidence_fields_invalid")
    if digest(host_evidence) != evidence_pin:
        _fail("evidence_pin_mismatch")
    if host_evidence["schema"] != EVIDENCE_SCHEMA:
        _fail("evidence_schema_invalid")
    if (host_evidence["candidate_sha256"] != child_pin or
            host_evidence["parent_sha256"] != parent_pin):
        _fail("artifact_binding_mismatch")
    if host_evidence["repository"] != expected_repository:
        _fail("repository_mismatch")
    observed = _timestamp(host_evidence["observed_at_utc"])
    now = _timestamp(host_now_utc)
    elapsed = (now - observed).total_seconds()
    if elapsed < 0 or elapsed > _MAX_AGE_SECONDS:
        _fail("observation_stale_or_future")
    gates = host_evidence["gates"]
    if type(gates) is not dict or set(gates) != set(_GATE_NAMES):
        _fail("gate_set_invalid")
    if any(type(gates[name]) is not str or gates[name] not in _STATES
           for name in _GATE_NAMES):
        _fail("gate_state_invalid")

    pinned = inspect_pinned_candidate(
        candidate_path, expected_candidate_sha256=child_pin,
        parent_path=parent_path, expected_parent_sha256=parent_pin,
    )
    failed = [name for name in _GATE_NAMES if gates[name] == "fail"]
    missing = [name for name in _GATE_NAMES if gates[name] == "not_run"]
    if failed:
        state, next_step = "blocked_failed_validation", "stop_and_review_failed_checks"
    elif missing:
        state, next_step = "blocked_incomplete_validation", "run_missing_checks_in_isolated_checkout"
    else:
        state, next_step = "ready_for_explicit_owner_review_only", "obtain_fresh_ref_check_and_owner_approval"
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "component_version": VERSION,
        "state": state,
        "next_safe_step": next_step,
        "repository": expected_repository,
        "candidate_version": pinned["candidate_version"],
        "parent_version": pinned["parent_version"],
        "candidate_sha256": child_pin,
        "parent_sha256": parent_pin,
        "pinned_preflight_fingerprint_sha256": pinned["report_fingerprint_sha256"],
        "host_evidence_sha256": evidence_pin,
        "gate_results": {name: gates[name] for name in _GATE_NAMES},
        "failed_gates": failed,
        "not_run_gates": missing,
        "owner_approval_required": True,
        "production_integrated": False,
        "authority": dict(_AUTHORITY),
        "learning_hook": {
            "state": "proposed_observation_not_written",
            "reason_codes": ["validation_failed_" + name for name in failed] +
                            ["validation_missing_" + name for name in missing],
            "next_step_requires_fresh_trusted_host_observation": True,
        },
        "limits": (
            "Trusted host must authenticate its test evidence and repository; "
            "checksums do not prove test execution or software safety. "
            "No write, integration, approval, deployment or promotion occurs."
        ),
    }
    report["report_fingerprint_sha256"] = digest(report)
    return report
