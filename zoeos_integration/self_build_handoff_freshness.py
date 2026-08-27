from __future__ import annotations

import hashlib
import json
import re

HANDOFF_SEAL_SCHEMA = "zoeos.self-build-handoff-seal.v1"
SCHEMA = "zoeos.self-build-handoff-freshness.v1"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class SelfBuildHandoffFreshnessError(ValueError):
    pass


def _fingerprint_without_field(payload: dict, field: str = "fingerprint_sha256") -> str:
    material = dict(payload)
    material.pop(field, None)
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _require_integrity(payload: dict) -> str:
    claimed = str(payload.get("fingerprint_sha256") or "").lower()
    if not _HEX64_RE.fullmatch(claimed):
        raise SelfBuildHandoffFreshnessError("handoff_seal_fingerprint_missing_or_invalid")
    actual = _fingerprint_without_field(payload)
    if claimed != actual:
        raise SelfBuildHandoffFreshnessError("handoff_seal_fingerprint_mismatch")
    return claimed


def verify_self_build_handoff_freshness(
    handoff_seal: dict,
    *,
    current_commit_sha: str,
    expected_handoff_fingerprint_sha256: str | None = None,
) -> dict:
    """Revalidate a sealed self-build handoff at the point it is consumed.

    This closes the time-of-check/time-of-use gap between sealing and the
    existing self-change preflight. The result is deterministic evidence only
    and grants no command, edit, push, merge, or promotion authority.
    """
    if not isinstance(handoff_seal, dict):
        raise SelfBuildHandoffFreshnessError("handoff_seal_must_be_object")

    current = str(current_commit_sha or "").strip().lower()
    if not _SHA_RE.fullmatch(current):
        raise SelfBuildHandoffFreshnessError("current_commit_sha_must_be_40_hex")

    seal_fp = _require_integrity(handoff_seal)
    if expected_handoff_fingerprint_sha256 is not None:
        expected_fp = str(expected_handoff_fingerprint_sha256 or "").strip().lower()
        if not _HEX64_RE.fullmatch(expected_fp):
            raise SelfBuildHandoffFreshnessError("expected_handoff_fingerprint_sha256_must_be_64_hex")
        if expected_fp != seal_fp:
            raise SelfBuildHandoffFreshnessError("unexpected_handoff_seal_fingerprint")

    blockers: list[str] = []
    if handoff_seal.get("schema") != HANDOFF_SEAL_SCHEMA:
        blockers.append("unexpected_handoff_seal_schema")

    baseline = str(handoff_seal.get("baseline_commit_sha") or "").strip().lower()
    if not _SHA_RE.fullmatch(baseline):
        blockers.append("handoff_seal_baseline_invalid")
    elif baseline != current:
        blockers.append("project_state_advanced_after_handoff_seal")

    if handoff_seal.get("sealed_for") != "self_change_preflight":
        blockers.append("unexpected_handoff_target")
    if handoff_seal.get("ready_for_self_change_preflight") is not True:
        blockers.append("handoff_seal_not_ready")
    if list(handoff_seal.get("blockers") or []):
        blockers.append("handoff_seal_has_blockers")

    safe_authority = {
        "mode": "advisory_only",
        "may_execute_commands": False,
        "may_edit_files": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }
    if dict(handoff_seal.get("authority") or {}) != safe_authority:
        blockers.append("handoff_seal_authority_escalation")

    result = {
        "schema": SCHEMA,
        "handoff_seal_fingerprint_sha256": seal_fp,
        "sealed_baseline_commit_sha": baseline,
        "current_commit_sha": current,
        "fresh_for_self_change_preflight": not blockers,
        "blockers": sorted(dict.fromkeys(blockers)),
        "handoff": "self_change_preflight",
        "authority": safe_authority,
    }
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    result["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return result
