from __future__ import annotations

import hashlib
import json
import re

READINESS_SCHEMA = "zoeos.self-build-readiness.v1"
VERIFICATION_SCHEMA = "zoeos.self-build-readiness-verification.v1"
SCHEMA = "zoeos.self-build-handoff-seal.v1"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class SelfBuildHandoffSealError(ValueError):
    pass


def _fingerprint_without_field(payload: dict, field: str = "fingerprint_sha256") -> str:
    material = dict(payload)
    material.pop(field, None)
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _require_integrity(payload: dict, *, label: str) -> str:
    claimed = str(payload.get("fingerprint_sha256") or "").lower()
    if not _HEX64_RE.fullmatch(claimed):
        raise SelfBuildHandoffSealError(f"{label}_fingerprint_missing_or_invalid")
    actual = _fingerprint_without_field(payload)
    if claimed != actual:
        raise SelfBuildHandoffSealError(f"{label}_fingerprint_mismatch")
    return claimed


def seal_self_build_handoff(
    readiness_packet: dict,
    verification: dict,
    *,
    expected_baseline_commit_sha: str,
) -> dict:
    """Bind one verified readiness decision to its exact readiness packet.

    The seal is deterministic evidence for self-change preflight. It has no
    execution, editing, push, merge, or promotion authority.
    """
    if not isinstance(readiness_packet, dict):
        raise SelfBuildHandoffSealError("readiness_packet_must_be_object")
    if not isinstance(verification, dict):
        raise SelfBuildHandoffSealError("verification_must_be_object")

    baseline = str(expected_baseline_commit_sha or "").strip().lower()
    if not _SHA_RE.fullmatch(baseline):
        raise SelfBuildHandoffSealError("expected_baseline_commit_sha_must_be_40_hex")

    readiness_fp = _require_integrity(readiness_packet, label="readiness")
    verification_fp = _require_integrity(verification, label="verification")

    blockers: list[str] = []
    if readiness_packet.get("schema") != READINESS_SCHEMA:
        blockers.append("unexpected_readiness_schema")
    if verification.get("schema") != VERIFICATION_SCHEMA:
        blockers.append("unexpected_verification_schema")
    if str(readiness_packet.get("baseline_commit_sha") or "").lower() != baseline:
        blockers.append("readiness_baseline_mismatch")
    if str(verification.get("baseline_commit_sha") or "").lower() != baseline:
        blockers.append("verification_baseline_mismatch")
    if verification.get("readiness_fingerprint_sha256") != readiness_fp:
        blockers.append("verification_not_bound_to_readiness_packet")
    if readiness_packet.get("ready_for_self_change_preflight") is not True:
        blockers.append("readiness_packet_not_ready")
    if verification.get("ready_for_self_change_preflight_handoff") is not True:
        blockers.append("verification_not_ready")
    if list(readiness_packet.get("blockers") or []):
        blockers.append("readiness_packet_has_blockers")
    if list(verification.get("blockers") or []):
        blockers.append("verification_has_blockers")
    if readiness_packet.get("handoff") != "self_change_preflight":
        blockers.append("unexpected_readiness_handoff")
    if verification.get("handoff") != "self_change_preflight":
        blockers.append("unexpected_verification_handoff")

    safe_authority = {
        "mode": "advisory_only",
        "may_execute_commands": False,
        "may_edit_files": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }
    if dict(readiness_packet.get("authority") or {}) != safe_authority:
        blockers.append("readiness_authority_escalation")
    if dict(verification.get("authority") or {}) != safe_authority:
        blockers.append("verification_authority_escalation")

    seal = {
        "schema": SCHEMA,
        "baseline_commit_sha": baseline,
        "readiness_schema": readiness_packet.get("schema"),
        "verification_schema": verification.get("schema"),
        "readiness_fingerprint_sha256": readiness_fp,
        "verification_fingerprint_sha256": verification_fp,
        "sealed_for": "self_change_preflight",
        "ready_for_self_change_preflight": not blockers,
        "blockers": sorted(dict.fromkeys(blockers)),
        "authority": safe_authority,
    }
    canonical = json.dumps(seal, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    seal["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return seal
