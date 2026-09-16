"""Prepare a verified safe-step learning transition for explicit persistence review.

This module is deliberately read-only. It reconstructs the predecessor receipt
verification from independently retained anchors, verifies the transferred
verification report byte-for-byte, and only then exposes the exact candidate
memory for a separate human/host persistence decision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

from zoeos_integration.safe_step_evidence_receipt_verifier import (
    EvidenceReceiptVerificationError,
    verify_candidate_update,
)

SCHEMA = "zoeos.safe-step-learning-admission.v1"
MAX_PAYLOAD_BYTES = 2 * 1024 * 1024
_HEX64 = re.compile(r"[0-9a-f]{64}")
_REQUEST_FIELDS = {"memory", "evidence", "receipt", "verification"}


class LearningAdmissionError(ValueError):
    """Raised when a learning handoff is not safe to prepare for persistence review."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise LearningAdmissionError("payload_not_canonical_json") from exc


def _authority() -> dict[str, bool]:
    return {
        "may_edit_files": False,
        "may_execute_commands": False,
        "may_merge": False,
        "may_promote": False,
        "may_stage_or_push": False,
        "may_persist_memory": False,
    }


def _seal(payload: dict[str, Any]) -> dict[str, Any]:
    payload["fingerprint_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
    return payload


def _valid_anchor(value: Any) -> bool:
    return type(value) is str and _HEX64.fullmatch(value) is not None


def build_admission_candidate(
    memory: dict[str, Any],
    evidence: dict[str, Any],
    receipt: dict[str, Any],
    verification: dict[str, Any],
    *,
    expected_memory_fingerprint_sha256: str,
    expected_receipt_fingerprint_sha256: str,
    expected_verification_fingerprint_sha256: str,
) -> dict[str, Any]:
    """Reverify a transition and emit its exact memory as a review-only candidate.

    The verification fingerprint must be retained independently from the
    transferred verification report. This function performs no file writes and
    does not grant persistence or next-step execution authority.
    """
    if not _valid_anchor(expected_verification_fingerprint_sha256):
        raise LearningAdmissionError("verification_anchor_invalid")

    encoded = _canonical(
        {
            "memory": memory,
            "evidence": evidence,
            "receipt": receipt,
            "verification": verification,
        }
    )
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise LearningAdmissionError("payload_too_large")

    try:
        reconstructed = verify_candidate_update(
            memory,
            evidence,
            receipt,
            expected_memory_fingerprint_sha256=expected_memory_fingerprint_sha256,
            expected_receipt_fingerprint_sha256=expected_receipt_fingerprint_sha256,
        )
    except EvidenceReceiptVerificationError as exc:
        raise LearningAdmissionError(f"receipt_verification_failed:{exc}") from exc

    if reconstructed.get("fingerprint_sha256") != expected_verification_fingerprint_sha256:
        raise LearningAdmissionError("verification_anchor_mismatch")
    if _canonical(verification) != _canonical(reconstructed):
        raise LearningAdmissionError("verification_report_mismatch")

    candidate_memory = receipt.get("candidate_memory")
    if type(candidate_memory) is not dict:
        raise LearningAdmissionError("candidate_memory_missing")
    candidate_fingerprint = hashlib.sha256(_canonical(candidate_memory)).hexdigest()
    if candidate_fingerprint != reconstructed.get("candidate_memory_fingerprint_sha256"):
        raise LearningAdmissionError("candidate_memory_fingerprint_mismatch")

    appended = reconstructed.get("appended_evidence")
    if type(appended) is not dict or appended.get("result") not in {"success", "failure"}:
        raise LearningAdmissionError("verified_evidence_result_invalid")

    failed = appended["result"] == "failure"
    status = (
        "failure_evidence_ready_for_explicit_persistence_review"
        if failed
        else "ready_for_explicit_persistence_review"
    )
    next_safe_action = (
        "review_and_persist_failure_evidence_then_halt_next_step"
        if failed
        else "review_candidate_memory_before_external_persistence"
    )

    return _seal(
        {
            "schema": SCHEMA,
            "status": status,
            "scope": "verified_learning_transition_admission_not_persistence",
            "verification_fingerprint_sha256": expected_verification_fingerprint_sha256,
            "input_memory_fingerprint_sha256": expected_memory_fingerprint_sha256,
            "receipt_fingerprint_sha256": expected_receipt_fingerprint_sha256,
            "candidate_memory_fingerprint_sha256": candidate_fingerprint,
            "appended_evidence": appended,
            "candidate_memory": candidate_memory,
            "authority": _authority(),
            "learning_hook": {
                "observed_state": (
                    "verified_failure_learning_transition_ready_for_review"
                    if failed
                    else "verified_success_learning_transition_ready_for_review"
                ),
                "next_safe_action": next_safe_action,
                "reusable_rules": [
                    "Reconstruct predecessor verification before admitting learning memory.",
                    "Retain verification fingerprints independently of transferred reports.",
                    "Persistence remains an explicit external review action.",
                    "Persist failures as failures and halt next-step planning until reviewed.",
                ],
            },
        }
    )


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise LearningAdmissionError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(_value: str) -> Any:
    raise LearningAdmissionError("nonfinite_json_number")


def _decode_request(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_PAYLOAD_BYTES:
        raise LearningAdmissionError("payload_too_large")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except LearningAdmissionError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise LearningAdmissionError("invalid_json") from exc
    if type(value) is not dict or set(value) != _REQUEST_FIELDS:
        raise LearningAdmissionError("request_fields_invalid")
    return value


def _blocked(reason: str) -> dict[str, Any]:
    return _seal(
        {
            "schema": SCHEMA,
            "status": "blocked",
            "reason": reason,
            "scope": "verified_learning_transition_admission_not_persistence",
            "authority": _authority(),
            "learning_hook": {
                "observed_state": "learning_admission_rejected",
                "next_safe_action": "retain_rejection_and_review_learning_handoff",
                "reusable_rules": [
                    "Never repair, persist, or advance suspect learning state inside the admission gate."
                ],
            },
        }
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-memory-sha256", required=True)
    parser.add_argument("--expected-receipt-sha256", required=True)
    parser.add_argument("--expected-verification-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        request = _decode_request(sys.stdin.buffer.read(MAX_PAYLOAD_BYTES + 1))
        result = build_admission_candidate(
            **request,
            expected_memory_fingerprint_sha256=args.expected_memory_sha256,
            expected_receipt_fingerprint_sha256=args.expected_receipt_sha256,
            expected_verification_fingerprint_sha256=args.expected_verification_sha256,
        )
    except LearningAdmissionError as exc:
        result = _blocked(str(exc))
    except OSError:
        result = _blocked("input_unreadable")
    print(_canonical(result).decode("utf-8"))
    return 0 if result["status"] != "blocked" else 2


if __name__ == "__main__":
    sys.exit(main())
