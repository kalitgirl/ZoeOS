from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .autonomy_policy import validate_autonomy_charter
from .next_step_planner import NextStepPlanner, build_planner_evidence
from .project_state_snapshot import ProjectStateSnapshot
from .stable_baseline import (
    StableBaselineResolutionError,
    resolve_verified_stable_baseline,
)
from .version_pin_drift import scan_version_pin_drift
from .versioned_skill_compatibility import (
    VersionedSkillCompatibilityError,
    validate_versioned_skill_contract,
)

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


def _revalidate_stable_baseline_evidence(root: Path, expected, current_repository_commit_sha: str):
    """Recompute readiness-bound stable-release evidence without executing project code."""
    if expected is None:
        return True, None, []
    if not isinstance(expected, dict):
        return False, None, ["stable_baseline_evidence_invalid"]
    try:
        current = resolve_verified_stable_baseline(
            root,
            current_repository_commit_sha=current_repository_commit_sha,
        )
    except StableBaselineResolutionError as exc:
        return False, None, [f"stable_baseline:{exc}"]
    except (OSError, UnicodeError) as exc:
        return False, None, [f"stable_baseline_revalidation_failed:{exc.__class__.__name__}"]

    blockers: list[str] = []
    if current != expected:
        blockers.append("stable_baseline_evidence_drift")
    return not blockers, current, blockers


def _revalidate_versioned_skill_evidence(root: Path, expected):
    """Recompute readiness-bound versioned-skill evidence without executing skill code."""
    if expected is None:
        return True, None, []
    if not isinstance(expected, dict):
        return False, None, ["versioned_skill_evidence_invalid"]

    try:
        compatibility = validate_versioned_skill_contract(root)
    except VersionedSkillCompatibilityError as exc:
        return False, None, [f"versioned_skill_compatibility:{exc}"]

    try:
        drift = scan_version_pin_drift(root)
    except (VersionedSkillCompatibilityError, OSError, UnicodeError, ValueError) as exc:
        return False, None, [f"version_pin_drift_scan_failed:{exc.__class__.__name__}"]

    current = {
        "compatibility": compatibility,
        "version_pin_drift": drift,
    }
    blockers = [
        f"version_pin_drift:{item}"
        for item in drift.get("upgrade_blockers", [])
    ]
    if current != expected:
        blockers.append("versioned_skill_evidence_drift")
    return not blockers, current, blockers


def _revalidate_next_step_planner_evidence(root: Path, expected):
    """Recompute advisory planner evidence so stale plans cannot cross the handoff boundary."""
    if expected is None:
        return True, None, []
    if not isinstance(expected, dict):
        return False, None, ["next_step_planner_evidence_invalid"]
    try:
        proposal = NextStepPlanner(root).propose()
        current = build_planner_evidence(proposal)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        return False, None, [f"next_step_planner_revalidation_failed:{exc.__class__.__name__}"]

    blockers: list[str] = []
    state = dict(proposal.get("state") or {})
    if state.get("next_step_backlog_status") == "invalid":
        blockers.append(f"next_step_capability_backlog:{state.get('next_step_backlog_error') or 'invalid'}")
    if current != expected:
        blockers.append("next_step_planner_evidence_drift")
    return not blockers, current, blockers


def verify_self_build_readiness(root, packet: dict, *, expected_baseline_commit_sha: str) -> dict:
    """Revalidate readiness evidence immediately before self-change preflight handoff."""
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

    stable_baseline_current, current_stable_baseline_evidence, stable_baseline_blockers = (
        _revalidate_stable_baseline_evidence(
            root,
            packet.get("stable_baseline_evidence"),
            expected_sha,
        )
    )
    blockers.extend(stable_baseline_blockers)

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

    versioned_skill_current, current_versioned_evidence, versioned_blockers = (
        _revalidate_versioned_skill_evidence(root, packet.get("versioned_skill_evidence"))
    )
    blockers.extend(versioned_blockers)

    planner_current, current_planner_evidence, planner_blockers = _revalidate_next_step_planner_evidence(
        root,
        packet.get("next_step_planner_evidence"),
    )
    blockers.extend(planner_blockers)

    stable_baseline_fingerprint = None
    if current_stable_baseline_evidence is not None:
        stable_baseline_fingerprint = current_stable_baseline_evidence.get("fingerprint_sha256")

    compatibility_fingerprint = None
    drift_fingerprint = None
    if current_versioned_evidence is not None:
        compatibility_fingerprint = current_versioned_evidence["compatibility"].get("fingerprint_sha256")
        drift_fingerprint = current_versioned_evidence["version_pin_drift"].get("fingerprint_sha256")

    planner_fingerprint = None
    if current_planner_evidence is not None:
        planner_fingerprint = current_planner_evidence.get("fingerprint_sha256")

    result = {
        "schema": SCHEMA,
        "readiness_schema": packet.get("schema"),
        "baseline_commit_sha": expected_sha,
        "readiness_fingerprint_sha256": claimed_fingerprint,
        "packet_integrity_ok": claimed_fingerprint == actual_fingerprint,
        "control_snapshot_current": bool(drift.get("ok")),
        "stable_baseline_evidence_current": stable_baseline_current,
        "current_stable_baseline_fingerprint_sha256": stable_baseline_fingerprint,
        "autonomy_charter_current": autonomy_current,
        "autonomy_charter_evidence": autonomy_current_evidence,
        "versioned_skill_evidence_current": versioned_skill_current,
        "current_versioned_skill_compatibility_fingerprint_sha256": compatibility_fingerprint,
        "current_version_pin_drift_fingerprint_sha256": drift_fingerprint,
        "next_step_planner_evidence_current": planner_current,
        "current_next_step_planner_fingerprint_sha256": planner_fingerprint,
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
