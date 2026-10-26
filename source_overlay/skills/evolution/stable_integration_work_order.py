"""Read-only, fail-closed ZoeOS application validation work-order planner.

Consumes an independently pinned si22 readiness report plus a fresh trusted-host
repository observation. Proposes ONE safe next validation action; never runs
commands, changes a checkout, grants authority, or writes learning data.

A SHA-256 pin is only an integrity comparison. Caller must independently
authenticate the source of its pins, Git observation, and validation results.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, Mapping

from .stable_integration_evidence_gate import (
    SCHEMA as INPUT_SCHEMA,
    _AUTHORITY as DENIED_AUTHORITY,
    _GATE_NAMES as GATE_NAMES,
    digest as digest_si22,
)

SCHEMA = "zoeos.integration-validation-work-order.v1"
VERSION = "0.2.0"
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_REF = re.compile(r"refs/heads/[A-Za-z0-9_][A-Za-z0-9_.\-/]{0,180}\Z")
_UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")
_MAX_HEAD_AGE_SECONDS = 300
_MAX_HISTORY = 16
_MAX_RECEIPT_BYTES = 16384
_INPUT_FIELDS = frozenset((
    "schema", "component_version", "state", "next_safe_step", "repository",
    "candidate_version", "parent_version", "candidate_sha256", "parent_sha256",
    "pinned_preflight_fingerprint_sha256", "host_evidence_sha256",
    "gate_results", "failed_gates", "not_run_gates", "owner_approval_required",
    "production_integrated", "authority", "learning_hook", "limits",
    "report_fingerprint_sha256",
))
_EXPECTED_STATES = {
    "blocked_failed_validation": "stop_and_review_failed_checks",
    "blocked_incomplete_validation": "run_missing_checks_in_isolated_checkout",
    "ready_for_explicit_owner_review_only": "obtain_fresh_ref_check_and_owner_approval",
}


class StableIntegrationWorkOrderError(ValueError):
    """Input evidence is unsafe, inauthentic or inconsistent for planning."""


def _fail(code: str) -> None:
    raise StableIntegrationWorkOrderError("integration_work_order_" + code)


def _digest(payload: Any) -> str:
    try:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError) as exc:
        raise StableIntegrationWorkOrderError("integration_work_order_invalid_json") from exc
    if len(encoded) > _MAX_RECEIPT_BYTES:
        _fail("oversized")
    return hashlib.sha256(encoded).hexdigest()


def _hex(value: Any, expr: re.Pattern[str], label: str) -> str:
    if type(value) is not str or not expr.fullmatch(value):
        _fail(label + "_invalid")
    return value


def _utc(value: Any) -> datetime:
    if type(value) is not str or not _UTC.fullmatch(value):
        _fail("timestamp_invalid")
    try:
        dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise StableIntegrationWorkOrderError("integration_work_order_timestamp_invalid") from exc
    if dt.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        _fail("timestamp_invalid")
    return dt


def _repository(value: Any) -> str:
    if type(value) is not str or not _REPOSITORY.fullmatch(value):
        _fail("repository_invalid")
    owner, name = value.split("/")
    if owner in (".", "..") or name in (".", "..") or name.endswith(".git"):
        _fail("repository_invalid")
    return value


def _ref(value: Any) -> str:
    if type(value) is not str or not _REF.fullmatch(value):
        _fail("branch_invalid")
    path = value[len("refs/heads/"):]
    if (".." in path or "//" in path or "/." in path or path.endswith(("/", ".", ".lock"))
            or "@{" in path):
        _fail("branch_invalid")
    return value


def _review_gate_consistency(review: Mapping[str, Any]) -> tuple[dict[str, str], list[str], list[str]]:
    if type(review) is not dict or set(review) != _INPUT_FIELDS:
        _fail("report_fields_invalid")
    if review["schema"] != INPUT_SCHEMA:
        _fail("report_schema_invalid")
    if type(review["owner_approval_required"]) is not bool or review["owner_approval_required"] is not True:
        _fail("authority_invalid")
    if review["production_integrated"] is not False:
        _fail("authority_invalid")
    authority = review["authority"]
    if (type(authority) is not dict or set(authority) != set(DENIED_AUTHORITY)
            or any(type(authority[key]) is not bool or authority[key] is not False
                   for key in DENIED_AUTHORITY)):
        _fail("authority_invalid")
    if type(review["gate_results"]) is not dict or set(review["gate_results"]) != set(GATE_NAMES):
        _fail("gate_set_invalid")
    gates = review["gate_results"]
    if any(type(gates[g]) is not str or gates[g] not in ("pass", "fail", "not_run") for g in GATE_NAMES):
        _fail("gate_value_invalid")
    fail = [g for g in GATE_NAMES if gates[g] == "fail"]
    missing = [g for g in GATE_NAMES if gates[g] == "not_run"]
    if type(review["failed_gates"]) is not list or review["failed_gates"] != fail:
        _fail("failed_gates_inconsistent")
    if type(review["not_run_gates"]) is not list or review["not_run_gates"] != missing:
        _fail("missing_gates_inconsistent")
    state = ("blocked_failed_validation" if fail else
             "blocked_incomplete_validation" if missing else
             "ready_for_explicit_owner_review_only")
    if review["state"] != state or review["next_safe_step"] != _EXPECTED_STATES[state]:
        _fail("state_inconsistent")
    hook = review["learning_hook"]
    if (type(hook) is not dict or hook.get("state") != "proposed_observation_not_written"
            or hook.get("next_step_requires_fresh_trusted_host_observation") is not True
            or hook.get("reason_codes") != ["validation_failed_" + g for g in fail] +
                                         ["validation_missing_" + g for g in missing]):
        _fail("learning_hook_inconsistent")
    return dict(gates), fail, missing


def prepare_integration_work_order(
    *,
    pinned_review: dict[str, Any],
    independently_expected_report_sha256: str,
    expected_candidate_sha256: str,
    expected_repository: str,
    observed_branch_ref: str,
    observed_commit_sha1: str,
    host_observed_at_utc: str,
    host_now_utc: str,
    recent_attempts: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Validate si22 evidence and return ONE non-executable next-step work order.

    `recent_attempts` is ordered oldest to newest; entries contain only exact
    {gate, outcome, attempt_id} receipts recorded by a trusted host. The
    three-failure stop rule uses *consecutive* failures for the same gate,
    resetting after a recorded pass for that gate. Output pins the full ordered
    history so different histories cannot share an otherwise equal work-order
    fingerprint. Host authentication of attempt receipts remains external.
    """
    pin = _hex(independently_expected_report_sha256, _SHA256, "report_pin")
    candidate = _hex(expected_candidate_sha256, _SHA256, "candidate_pin")
    repo = _repository(expected_repository)
    branch = _ref(observed_branch_ref)
    head = _hex(observed_commit_sha1, _SHA1, "commit")
    observed = _utc(host_observed_at_utc)
    now = _utc(host_now_utc)
    age = (now - observed).total_seconds()
    if age < 0 or age > _MAX_HEAD_AGE_SECONDS:
        _fail("head_observation_stale_or_future")
    if type(pinned_review) is not dict or set(pinned_review) != _INPUT_FIELDS:
        _fail("report_fields_invalid")
    # Independently trusted checksum must be supplied by host, not copied from report.
    if _digest(pinned_review) != pin:
        _fail("report_pin_mismatch")
    self_pin = _hex(pinned_review["report_fingerprint_sha256"], _SHA256, "embedded_fingerprint")
    body = dict(pinned_review)
    del body["report_fingerprint_sha256"]
    if digest_si22(body) != self_pin:
        _fail("embedded_fingerprint_mismatch")
    if pinned_review["candidate_sha256"] != candidate:
        _fail("candidate_binding_mismatch")
    if pinned_review["repository"] != repo:
        _fail("repository_binding_mismatch")
    gates, failed, missing = _review_gate_consistency(pinned_review)

    attempts = [] if recent_attempts is None else recent_attempts
    if type(attempts) is not list or len(attempts) > _MAX_HISTORY:
        _fail("history_invalid")
    failures: dict[str, int] = {g: 0 for g in GATE_NAMES}
    consecutive_failures: dict[str, int] = {g: 0 for g in GATE_NAMES}
    seen = set()
    for entry in attempts:
        if type(entry) is not dict or set(entry) != {"gate", "outcome", "attempt_id"}:
            _fail("history_entry_invalid")
        gate, outcome, attempt_id = entry["gate"], entry["outcome"], entry["attempt_id"]
        if type(gate) is not str or gate not in GATE_NAMES or type(outcome) is not str or outcome not in ("pass", "fail"):
            _fail("history_entry_invalid")
        if type(attempt_id) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", attempt_id):
            _fail("history_entry_invalid")
        if attempt_id in seen:
            _fail("history_replay")
        seen.add(attempt_id)
        if outcome == "fail":
            failures[gate] += 1
            consecutive_failures[gate] += 1
        else:
            # A success resets only this gate's failure streak; unrelated
            # gates must not affect it. The input order is chronological.
            consecutive_failures[gate] = 0

    # Bind the exact ordered, validated attempt receipts to the result. Prior
    # versions only emitted count + target failure count, letting materially
    # different input histories produce indistinguishable report fingerprints.
    history_sha256 = _digest(attempts)

    target = (failed or missing or [None])[0]
    if failed:
        if consecutive_failures[target] >= 3:
            action = "stop_repeated_failures_request_owner_review"
            reason = "validation_failure_retry_limit"
        else:
            action = "inspect_failed_gate_with_trusted_host"
            reason = "validation_failure_needs_diagnosis"
    elif missing:
        action = "collect_next_missing_gate_in_isolated_checkout"
        reason = "validation_incomplete"
    else:
        action = "request_explicit_owner_review_after_fresh_ref_check"
        reason = "all_host_checks_reported_pass_not_authorized"

    position = GATE_NAMES.index(target) if target is not None else len(GATE_NAMES)
    prerequisites = [g for g in GATE_NAMES[:position] if gates[g] != "pass"]
    out: dict[str, Any] = {
        "schema": SCHEMA,
        "component_version": VERSION,
        "repository": repo,
        "candidate_sha256": candidate,
        "pinned_input_report_sha256": pin,
        "verified_parent_sha256": pinned_review["parent_sha256"],
        "observed_branch_ref": branch,
        "observed_commit_sha1": head,
        "host_observed_at_utc": host_observed_at_utc,
        "head_observation_age_seconds": int(age),
        "action": action,
        "target_gate": target,
        "blocking_prerequisites": prerequisites,
        "all_gate_states": gates,
        "failed_gates": failed,
        "not_run_gates": missing,
        "recorded_failures_for_target": failures[target] if target is not None else 0,
        "consecutive_failures_for_target": consecutive_failures[target] if target is not None else 0,
        "recent_attempt_count": len(attempts),
        "ordered_attempt_history_sha256": history_sha256,
        "learning_hook": {
            "state": "proposed_observation_not_written",
            "reason_code": reason,
            "no_memory_write": True,
            "next_attempt_must_be_attested_by_trusted_host": True,
            "retry_limit_uses_consecutive_failure_streak": True,
            "attempt_history_is_authenticated_by_this_component": False,
        },
        "steps": [
            "Confirm connected repository and branch at the pinned observed commit.",
            "Review the named gate and its prerequisites in a disposable checkout; never execute candidate-supplied commands.",
            "Collect independently authenticated results and create a fresh si22 evidence report.",
            "Require explicit owner authorization before any integration or stable promotion.",
        ],
        "authority": dict(DENIED_AUTHORITY),
        "owner_approval_required": True,
        "production_integrated": False,
        "limits": "No code execution, credential access, memory write, push, merge or deployment. An independently pinned report does not establish its real-world truth.",
    }
    out["work_order_fingerprint_sha256"] = _digest(out)
    return out
