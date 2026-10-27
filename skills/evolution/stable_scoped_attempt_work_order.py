"""Fail-closed, read-only integration work order with scoped host attempt receipts.

An independently pinned attempt list is checked for exact candidate, repository,
branch, commit and chronological ordering before using si24's retry planner.
This compares evidence; it does NOT authenticate the host or authorize writes.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any

from .stable_integration_evidence_gate import _GATE_NAMES
from .stable_integration_work_order import (
    _digest, _utc, prepare_integration_work_order,
)

SCHEMA = "zoeos.integration-validation-scoped-work-order.v1"
VERSION = "0.1.0"
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_ATTEMPT = re.compile(r"[A-Za-z0-9_-]{1,48}\Z")
_RECEIPT_KEYS = frozenset((
    "attempt_id", "recorded_at_utc", "repository", "ref", "commit_sha1",
    "candidate_sha256", "gate", "outcome",
))
_MAX_ENTRIES = 16
_MAX_BYTES = 16384


class StableScopedAttemptWorkOrderError(ValueError):
    """An attempt history cannot be safely bound to the planned build."""


def _fail(code: str) -> None:
    raise StableScopedAttemptWorkOrderError("scoped_attempt_work_order_" + code)


def _canonical(value: Any) -> bytes:
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError) as exc:
        raise StableScopedAttemptWorkOrderError("scoped_attempt_work_order_invalid_json") from exc
    if len(raw) > _MAX_BYTES:
        _fail("history_oversized")
    return raw


def scoped_attempt_history_digest(value: Any) -> str:
    """Canonical SHA-256. The *trusted host* must store this pin separately."""
    return hashlib.sha256(_canonical(value)).hexdigest()


def prepare_scoped_integration_work_order(
    *,
    pinned_review: dict[str, Any],
    independently_expected_report_sha256: str,
    expected_candidate_sha256: str,
    expected_repository: str,
    observed_branch_ref: str,
    observed_commit_sha1: str,
    host_observed_at_utc: str,
    host_now_utc: str,
    scoped_recent_attempts: list[dict[str, str]],
    independently_expected_attempts_sha256: str,
) -> dict[str, Any]:
    """Return one non-executable validation action from host-pinned scoped receipts.

    The host must independently obtain *both* pins, current Git observation,
    and ordered receipts. Do not calculate a purportedly independent pin by
    simply hashing the untrusted list immediately before calling this function.
    """
    if type(independently_expected_attempts_sha256) is not str or not _SHA256.fullmatch(
            independently_expected_attempts_sha256):
        _fail("history_pin_invalid")
    if type(scoped_recent_attempts) is not list or len(scoped_recent_attempts) > _MAX_ENTRIES:
        _fail("history_invalid")
    history_pin = scoped_attempt_history_digest(scoped_recent_attempts)
    if history_pin != independently_expected_attempts_sha256:
        _fail("history_pin_mismatch")

    # Exact type equality matters: True == 1 must not be accepted as a status.
    if (type(expected_candidate_sha256) is not str or not _SHA256.fullmatch(expected_candidate_sha256)
            or type(observed_commit_sha1) is not str or not _SHA1.fullmatch(observed_commit_sha1)):
        _fail("binding_invalid")
    # The original si24 planner subsequently validates the repository, ref,
    # clock and pinned si22 review against independently supplied values.
    observed_at = _utc(host_observed_at_utc)
    seen_ids: set[str] = set()
    previous_time: datetime | None = None
    compact: list[dict[str, str]] = []
    for receipt in scoped_recent_attempts:
        if type(receipt) is not dict or set(receipt) != _RECEIPT_KEYS:
            _fail("receipt_fields_invalid")
        if (type(receipt["attempt_id"]) is not str or
                not _ATTEMPT.fullmatch(receipt["attempt_id"])):
            _fail("attempt_id_invalid")
        if receipt["attempt_id"] in seen_ids:
            _fail("attempt_replayed")
        seen_ids.add(receipt["attempt_id"])
        for key, expected in (("repository", expected_repository),
                              ("ref", observed_branch_ref),
                              ("commit_sha1", observed_commit_sha1),
                              ("candidate_sha256", expected_candidate_sha256)):
            if type(receipt[key]) is not str or receipt[key] != expected:
                _fail("receipt_scope_mismatch_" + key)
        if (type(receipt["gate"]) is not str or receipt["gate"] not in _GATE_NAMES
                or type(receipt["outcome"]) is not str
                or receipt["outcome"] not in ("pass", "fail")):
            _fail("receipt_outcome_invalid")
        when = _utc(receipt["recorded_at_utc"])
        if when > observed_at:
            _fail("receipt_after_head_observation")
        # Identical-second timestamps are ambiguous for retry ordering. Require
        # an unambiguous oldest-to-newest sequence, not a claimed sort order.
        if previous_time is not None and when <= previous_time:
            _fail("receipt_not_strictly_chronological")
        previous_time = when
        compact.append({key: receipt[key] for key in ("gate", "outcome", "attempt_id")})

    base = prepare_integration_work_order(
        pinned_review=pinned_review,
        independently_expected_report_sha256=independently_expected_report_sha256,
        expected_candidate_sha256=expected_candidate_sha256,
        expected_repository=expected_repository,
        observed_branch_ref=observed_branch_ref,
        observed_commit_sha1=observed_commit_sha1,
        host_observed_at_utc=host_observed_at_utc,
        host_now_utc=host_now_utc,
        recent_attempts=compact,
    )
    base.pop("work_order_fingerprint_sha256")
    base["schema"] = SCHEMA
    base["component_version"] = VERSION
    base["scoped_attempt_history_sha256"] = history_pin
    base["history_external_pin_matched"] = True
    base["history_scope"] = {
        "repository": expected_repository,
        "ref": observed_branch_ref,
        "commit_sha1": observed_commit_sha1,
        "candidate_sha256": expected_candidate_sha256,
    }
    base["learning_hook"]["history_independent_pin_checked"] = True
    base["learning_hook"]["history_cross_candidate_receipts_rejected"] = True
    # Hash matching cannot establish origin or a truthful test result.
    base["learning_hook"]["attempt_history_is_authenticated_by_this_component"] = False
    base["steps"].insert(2, "Match every attempt receipt to the independently observed candidate and commit; do not reuse attempts from another build.")
    base["limits"] += " Receipt SHA-256 is not an attestation; trusted-host provenance remains external."
    base["work_order_fingerprint_sha256"] = _digest(base)
    return base
