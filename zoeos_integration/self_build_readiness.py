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

SCHEMA = "zoeos.self-build-readiness.v1"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_STABLE_BASELINE_CONTROL = "STABLE_BASELINE_MANIFEST.json"
_VERSIONED_COMPAT_CONTROL = "VERSIONED_SKILL_COMPATIBILITY_MANIFEST.json"
_VERSION_PIN_DRIFT_CONTROL = "VERSION_PIN_DRIFT_MANIFEST.json"


class SelfBuildReadinessError(ValueError):
    pass


def _canonical_sha(value: str) -> str:
    sha = str(value or "").strip().lower()
    if not _SHA_RE.fullmatch(sha):
        raise SelfBuildReadinessError("baseline_commit_sha_must_be_40_hex")
    return sha


def _autonomy_evidence(root: Path, required: list[str]):
    if "ZOE_AUTONOMY_CHARTER.json" not in required:
        return None, None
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


def _stable_baseline_evidence(root: Path, required: list[str], current_repository_commit_sha: str):
    """Bind verified stable-release provenance when the inspection contract requires it."""
    if _STABLE_BASELINE_CONTROL not in required:
        return None, []
    try:
        evidence = resolve_verified_stable_baseline(
            root,
            current_repository_commit_sha=current_repository_commit_sha,
        )
    except StableBaselineResolutionError as exc:
        return None, [f"stable_baseline:{exc}"]
    except (OSError, UnicodeError) as exc:
        return None, [f"stable_baseline_resolution_failed:{exc.__class__.__name__}"]
    return evidence, []


def _versioned_skill_evidence(root: Path, required: list[str]):
    """Bind versioned-skill safety evidence only when the inspection contract requires it.

    This preserves older generic SelfBuildReadiness fixtures while making the
    current ZoeOS inspection contract fail closed on versioned-module drift.
    The validators are inspection-only and never import or execute scanned
    test modules.
    """
    wants_compatibility = _VERSIONED_COMPAT_CONTROL in required
    wants_drift = _VERSION_PIN_DRIFT_CONTROL in required
    if not (wants_compatibility or wants_drift):
        return None, []

    evidence = {
        "compatibility": None,
        "version_pin_drift": None,
    }
    blockers: list[str] = []

    try:
        contract = validate_versioned_skill_contract(root)
    except VersionedSkillCompatibilityError as exc:
        blockers.append(f"versioned_skill_compatibility:{exc}")
        return evidence, blockers

    if wants_compatibility:
        evidence["compatibility"] = contract

    if wants_drift:
        try:
            drift = scan_version_pin_drift(root)
        except VersionedSkillCompatibilityError as exc:
            blockers.append(f"versioned_skill_compatibility:{exc}")
        else:
            evidence["version_pin_drift"] = drift
            blockers.extend(f"version_pin_drift:{item}" for item in drift.get("upgrade_blockers", []))

    return evidence, sorted(set(blockers))


def build_self_build_readiness(root, *, system_version: str, baseline_commit_sha: str):
    """Build a deterministic, advisory-only packet for the next safe ZoeOS build step."""
    root = Path(root).resolve()
    sha = _canonical_sha(baseline_commit_sha)
    manifest_path = root / "SELF_INSPECTION_MANIFEST.json"
    if not manifest_path.is_file():
        required = []
        manifest_error = "SELF_INSPECTION_MANIFEST.json missing"
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            required = list(manifest.get("inspect_before_change") or [])
            manifest_error = None
        except Exception as exc:
            required = []
            manifest_error = f"SELF_INSPECTION_MANIFEST.json invalid: {exc.__class__.__name__}"

    snapshot = ProjectStateSnapshot(root).capture(required, system_version=system_version)
    planner = NextStepPlanner(root).propose()
    planner_evidence = build_planner_evidence(planner)
    recommended = dict(planner.get("recommended") or {})
    planner_state = dict(planner.get("state") or {})
    stable_baseline_evidence, stable_baseline_blockers = _stable_baseline_evidence(root, required, sha)
    autonomy, autonomy_error = _autonomy_evidence(root, required)
    versioned_skill_evidence, versioned_skill_blockers = _versioned_skill_evidence(root, required)

    blockers = []
    if manifest_error:
        blockers.append(manifest_error)
    blockers.extend(f"missing_control_file:{p}" for p in snapshot.get("missing", []))
    blockers.extend(stable_baseline_blockers)
    if autonomy_error:
        blockers.append(autonomy_error)
    blockers.extend(versioned_skill_blockers)
    if planner_state.get("next_step_backlog_status") == "invalid":
        blockers.append(f"next_step_capability_backlog:{planner_state.get('next_step_backlog_error') or 'invalid'}")
    if recommended.get("executable") is not False:
        blockers.append("planner_proposal_not_explicitly_non_executable")

    packet = {
        "schema": SCHEMA,
        "system_version": str(system_version),
        "baseline_commit_sha": sha,
        "control_snapshot": snapshot,
        "stable_baseline_evidence": stable_baseline_evidence,
        "autonomy_charter_evidence": autonomy,
        "versioned_skill_evidence": versioned_skill_evidence,
        "next_step_planner_evidence": planner_evidence,
        "planner_state": planner_state,
        "recommended_next_step": recommended,
        "alternatives": list(planner.get("alternatives") or []),
        "ready_for_self_change_preflight": not blockers,
        "blockers": sorted(blockers),
        "handoff": "self_change_preflight",
        "authority": {
            "mode": "advisory_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    canonical = json.dumps(packet, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    packet["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return packet
