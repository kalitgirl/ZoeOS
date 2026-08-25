from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .project_state_snapshot import ProjectStateSnapshot

SCHEMA = "zoeos.self-build-readiness-verification.v1"
READINESS_SCHEMA = "zoeos.self-build-readiness.v1"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class SelfBuildReadinessVerificationError(ValueError):
    pass


def _fingerprint_without_field(payload: dict, field: str) -> str:
    material = dict(payload)
    material.pop(field, None)
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_self_build_readiness(
    root,
    packet: dict,
    *,
    expected_baseline_commit_sha: str,
) -> dict:
    """Revalidate a SelfBuildReadiness packet immediately before preflight handoff.

    Verification is hash-only and advisory. It checks packet integrity, baseline
    binding, safe authority, prior readiness, and current control-file state.
    It cannot execute commands, edit files, stage/push, merge, or promote.
    """
    root = Path(root).resolve()
    if not isinstance(packet, dict):
        raise SelfBuildReadinessVerificationError("readiness_packet_must_be_object")

    expected_sha = str(expected_baseline_commit_sha or "").strip().lower()
    if not _SHA_RE.fullmatch(expected_sha):
        raise SelfBuildReadinessVerificationError("expected_baseline_commit_sha_must_be_40_hex")

    blockers: list[str] = []
    if packet.get("schema") != READINESS_SCHEMA:
        blockers.append("unexpected_readiness_schema")

    claimed_fingerprint = str(packet.get("fingerprint_sha256") or "")
    actual_fingerprint = _fingerprint_without_field(packet, "fingerprint_sha256")
    if claimed_fingerprint != actual_fingerprint:
        blockers.append("readiness_packet_fingerprint_mismatch")

    packet_sha = str(packet.get("baseline_commit_sha") or "").lower()
    if packet_sha != expected_sha:
        blockers.append("baseline_commit_sha_mismatch")

    if packet.get("ready_for_self_change_preflight") is not True:
        blockers.append("readiness_packet_not_ready")

    if packet.get("handoff") != "self_change_preflight":
        blockers.append("unexpected_handoff_target")

    authority = dict(packet.get("authority") or {})
    required_authority = {
        "mode": "advisory_only",
        "may_execute_commands": False,
        "may_edit_files": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }
    if authority != required_authority:
        blockers.append("readiness_authority_escalation")

    snapshot = packet.get("control_snapshot")
    drift = {"ok": False, "changed": (), "missing": (), "added": ()}
    if not isinstance(snapshot, dict):
        blockers.append("control_snapshot_missing")
    else:
        try:
            comparison = ProjectStateSnapshot(root).compare(snapshot)
            drift = comparison.to_dict()
            if not comparison.ok:
                blockers.append("control_snapshot_drift")
        except Exception as exc:
            blockers.append(f"control_snapshot_revalidation_failed:{exc.__class__.__name__}")

    result = {
        "schema": SCHEMA,
        "readiness_schema": packet.get("schema"),
        "baseline_commit_sha": expected_sha,
        "readiness_fingerprint_sha256": claimed_fingerprint,
        "packet_integrity_ok": claimed_fingerprint == actual_fingerprint,
        "control_snapshot_current": bool(drift.get("ok")),
        "drift": {
            "changed": list(drift.get("changed") or []),
            "missing": list(drift.get("missing") or []),
            "added": list(drift.get("added") or []),
        },
        "ready_for_self_change_preflight_handoff": not blockers,
        "blockers": sorted(dict.fromkeys(blockers)),
        "handoff": "self_change_preflight" if not blockers else None,
        "authority": required_authority,
    }
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    result["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return result
