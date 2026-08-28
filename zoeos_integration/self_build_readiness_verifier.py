from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .autonomy_policy import validate_autonomy_charter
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


def _current_autonomy_evidence(root: Path):
    path = root / "ZOE_AUTONOMY_CHARTER.json"
    if not path.is_file():
        return None, "autonomy_charter_missing"
    try:
        charter = json.loads(path.read_text(encoding="utf-8"))
        validate_autonomy_charter(charter)
    except Exception as exc:
        return None, f"autonomy_charter_invalid:{exc.__class__.__name__}"
    canonical = json.dumps(charter, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {
        "schema": charter["schema"],
        "version": str(charter.get("version") or ""),
        "key_rule": charter["key_rule"],
        "default_posture": charter["default_posture"],
        "charter_fingerprint_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    }, None


def verify_self_build_readiness(root, packet: dict, *, expected_baseline_commit_sha: str) -> dict:
    """Revalidate a readiness packet and any autonomy charter it binds."""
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

    packet_autonomy = packet.get("autonomy_charter_evidence")
    autonomy_current = True
    autonomy_current_evidence = None
    if packet_autonomy is not None:
        if not isinstance(packet_autonomy, dict):
            blockers.append("autonomy_charter_evidence_invalid")
            autonomy_current = False
        else:
            autonomy_current_evidence, autonomy_error = _current_autonomy_evidence(root)
            if autonomy_error:
                blockers.append(autonomy_error)
                autonomy_current = False
            elif autonomy_current_evidence != packet_autonomy:
                blockers.append("autonomy_charter_evidence_drift")
                autonomy_current = False

    result = {
        "schema": SCHEMA,
        "readiness_schema": packet.get("schema"),
        "baseline_commit_sha": expected_sha,
        "readiness_fingerprint_sha256": claimed_fingerprint,
        "packet_integrity_ok": claimed_fingerprint == actual_fingerprint,
        "control_snapshot_current": bool(drift.get("ok")),
        "autonomy_charter_current": autonomy_current,
        "autonomy_charter_evidence": autonomy_current_evidence,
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
