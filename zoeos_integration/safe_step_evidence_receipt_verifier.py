"""Verify a p4 learning transition against independently retained fingerprints.

Read-only integrity checking, not an attestation that a build actually passed.
The caller owns the trust anchors; never obtain them from an untrusted receipt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

from zoeos_integration.safe_step_evidence_recorder import (
    SafeStepEvidenceRecorderError,
    build_candidate_update,
)

SCHEMA = "zoeos.safe-step-evidence-verification.v1"
MAX_PAYLOAD_BYTES = 2 * 1024 * 1024
_HEX64 = re.compile(r"[0-9a-f]{64}")
_ENTRY_FIELDS = {"result", "evidence_id", "finding", "learning_rules"}


class EvidenceReceiptVerificationError(ValueError):
    """An input, retained anchor, or recorder receipt failed verification."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise EvidenceReceiptVerificationError("payload_not_canonical_json") from exc


def _fields(value: Any, required: set[str], optional: set[str] | None = None) -> None:
    if type(value) is not dict or not required <= value.keys() or value.keys() - required - (optional or set()):
        raise EvidenceReceiptVerificationError("fields_invalid")


def _entry(value: Any, *, historical: bool = False) -> None:
    required = _ENTRY_FIELDS - {"learning_rules"}
    if historical:
        required = required | {"sequence"}
    _fields(value, required, {"learning_rules"})
    if historical and type(value["sequence"]) is not int:
        raise EvidenceReceiptVerificationError("sequence_type_invalid")
    if any(type(value[key]) is not str for key in ("result", "evidence_id", "finding")):
        raise EvidenceReceiptVerificationError("text_type_invalid")
    rules = value.get("learning_rules", [])
    if type(rules) is not list or len(rules) > 8 or any(type(rule) is not str for rule in rules):
        raise EvidenceReceiptVerificationError("rules_type_invalid")


def _strict_inputs(memory: Any, evidence: Any) -> None:
    _fields(memory, {"schema", "memory_id", "entries"})
    if type(memory["schema"]) is not str or type(memory["memory_id"]) is not str:
        raise EvidenceReceiptVerificationError("text_type_invalid")
    entries = memory["entries"]
    if type(entries) is not list or len(entries) > 32:
        raise EvidenceReceiptVerificationError("memory_entries_invalid")
    for entry in entries:
        _entry(entry, historical=True)
    _entry(evidence)


def _authority() -> dict[str, bool]:
    return {key: False for key in (
        "may_edit_files", "may_execute_commands", "may_merge", "may_promote",
        "may_stage_or_push", "may_persist_memory",
    )}


def _seal(result: dict[str, Any]) -> dict[str, Any]:
    result["fingerprint_sha256"] = hashlib.sha256(_canonical(result)).hexdigest()
    return result


def verify_candidate_update(
    memory: dict[str, Any], evidence: dict[str, Any], receipt: dict[str, Any], *,
    expected_memory_fingerprint_sha256: str, expected_receipt_fingerprint_sha256: str,
) -> dict[str, Any]:
    """Reconstruct the entire p4 receipt, check both anchors, then compare bytes.

    Raises EvidenceReceiptVerificationError without mutating any input. Matching
    hashes provide integrity only: they do not authenticate the caller's evidence
    or grant approval, persistence, execution, or publication authority.
    """
    for anchor in (expected_memory_fingerprint_sha256, expected_receipt_fingerprint_sha256):
        if type(anchor) is not str or _HEX64.fullmatch(anchor) is None:
            raise EvidenceReceiptVerificationError("anchor_invalid")
    encoded = _canonical({"memory": memory, "evidence": evidence, "receipt": receipt})
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise EvidenceReceiptVerificationError("payload_too_large")
    _strict_inputs(memory, evidence)
    try:
        expected = build_candidate_update(memory, evidence)
    except SafeStepEvidenceRecorderError as exc:
        raise EvidenceReceiptVerificationError(f"recorder_rejected:{exc}") from exc
    if expected["input_memory_fingerprint_sha256"] != expected_memory_fingerprint_sha256:
        raise EvidenceReceiptVerificationError("memory_anchor_mismatch")
    if expected["fingerprint_sha256"] != expected_receipt_fingerprint_sha256:
        raise EvidenceReceiptVerificationError("receipt_anchor_mismatch")
    # Compare canonical JSON, not Python equality (False == 0 and True == 1).
    if _canonical(receipt) != _canonical(expected):
        raise EvidenceReceiptVerificationError("receipt_mismatch")
    return _seal({
        "schema": SCHEMA,
        "status": "verified_candidate_transition",
        "scope": "receipt_integrity_not_build_attestation",
        "input_memory_fingerprint_sha256": expected_memory_fingerprint_sha256,
        "receipt_fingerprint_sha256": expected_receipt_fingerprint_sha256,
        "candidate_memory_fingerprint_sha256": expected["candidate_memory_fingerprint_sha256"],
        "appended_evidence": expected["appended_evidence"],
        "authority": _authority(),
        "learning_hook": {
            "observed_state": "evidence_receipt_verified",
            "next_safe_action": expected["learning_hook"]["next_safe_action"],
            "reusable_rules": [
                "Retain trust anchors separately from the receipt being verified.",
                "Receipt integrity is not proof of test execution or permission to persist memory.",
                "Keep failed evidence failed and require review before the next step.",
            ],
        },
    })


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceReceiptVerificationError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(_value: str) -> Any:
    raise EvidenceReceiptVerificationError("nonfinite_json_number")


def _decode_request(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_PAYLOAD_BYTES:
        raise EvidenceReceiptVerificationError("payload_too_large")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant)
    except EvidenceReceiptVerificationError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise EvidenceReceiptVerificationError("invalid_json") from exc
    _fields(value, {"memory", "evidence", "receipt"})
    return value


def _blocked(reason: str) -> dict[str, Any]:
    return _seal({
        "schema": SCHEMA, "status": "blocked", "reason": reason,
        "scope": "receipt_integrity_not_build_attestation", "authority": _authority(),
        "learning_hook": {
            "observed_state": "evidence_receipt_rejected",
            "next_safe_action": "retain_rejection_and_review_inputs",
            "reusable_rules": ["Never repair or overwrite suspect learning evidence during verification."],
        },
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-memory-sha256", required=True, help="Independently retained p4 memory fingerprint")
    parser.add_argument("--expected-receipt-sha256", required=True, help="Independently retained p4 receipt fingerprint")
    args = parser.parse_args(argv)
    try:
        request = _decode_request(sys.stdin.buffer.read(MAX_PAYLOAD_BYTES + 1))
        result = verify_candidate_update(
            **request, expected_memory_fingerprint_sha256=args.expected_memory_sha256,
            expected_receipt_fingerprint_sha256=args.expected_receipt_sha256,
        )
    except EvidenceReceiptVerificationError as exc:
        result = _blocked(str(exc))
    except OSError:
        result = _blocked("input_unreadable")
    print(_canonical(result).decode("utf-8"))
    return 0 if result["status"] == "verified_candidate_transition" else 2


if __name__ == "__main__":
    sys.exit(main())
