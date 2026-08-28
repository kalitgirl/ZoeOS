from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .autonomy_policy import validate_autonomy_charter
from .next_step_planner import NextStepPlanner
from .project_state_snapshot import ProjectStateSnapshot

SCHEMA = "zoeos.self-build-readiness.v1"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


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
    recommended = dict(planner.get("recommended") or {})
    autonomy, autonomy_error = _autonomy_evidence(root, required)

    blockers = []
    if manifest_error:
        blockers.append(manifest_error)
    blockers.extend(f"missing_control_file:{p}" for p in snapshot.get("missing", []))
    if autonomy_error:
        blockers.append(autonomy_error)
    if recommended.get("executable") is not False:
        blockers.append("planner_proposal_not_explicitly_non_executable")

    packet = {
        "schema": SCHEMA,
        "system_version": str(system_version),
        "baseline_commit_sha": sha,
        "control_snapshot": snapshot,
        "autonomy_charter_evidence": autonomy,
        "planner_state": planner.get("state") or {},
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
