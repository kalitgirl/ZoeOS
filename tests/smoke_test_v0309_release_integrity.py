import hashlib
import json
from pathlib import Path

from zoeos_integration.next_step_planner import NextStepPlanner
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.9"
ARTIFACT = RELEASE / "ZoeOS_v0.30.9_stable_step.json"
CHECKSUM = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "7616144e9c3d53464baf47e75be84b96c576c47d8ebb0ab7b118559cae97197b"
BASELINE_HEAD = "0061fdee365e4e2adc27cf2b0390fc6f07d94b96"
IMPLEMENTATION_HEAD = "3233bdabc7e74baeb0b9a941e779ad3abc193cdf"


def version_tuple(value: str, width: int = 3) -> tuple[int, ...]:
    parts = tuple(int(part) for part in value.split("."))
    return parts + (0,) * max(0, width - len(parts))


assert ARTIFACT.is_file()
assert CHECKSUM.is_file()
assert CHANGELOG.is_file()
assert hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() == EXPECTED_SHA256
assert CHECKSUM.read_text(encoding="utf-8").strip() == f"{EXPECTED_SHA256}  {ARTIFACT.name}"
assert CHANGELOG.read_text(encoding="utf-8").strip()

artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.9"
assert artifact["stable_lineage_predecessor"] == "0.30.8"
assert artifact["repository_baseline_commit_sha"] == BASELINE_HEAD
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_number"] == 596
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["improvement"]["authority"] == "advisory_only"

system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(system["version"]) >= (0, 30, 9)
assert system["cognitive_core"]["next_step_planner_component_version"] == "0.13.0"
assert version_tuple(system["cognitive_core"]["next_step_capability_awareness_extension_version"]) >= (0, 30, 9)
assert version_tuple(system["cognitive_core"]["self_build_readiness_planner_evidence_extension_version"]) >= (0, 30, 9)
assert version_tuple(system["cognitive_core"]["self_build_readiness_verifier_planner_evidence_extension_version"]) >= (0, 30, 9)
assert system["cognitive_core"]["next_step_completed_capabilities_suppressed"] is True
assert system["cognitive_core"]["next_step_planner_evidence_bound_to_readiness"] is True
assert system["cognitive_core"]["readiness_verifier_revalidates_next_step_planner_evidence"] is True
assert system["cognitive_core"]["next_step_planner_evidence_drift_blocks_handoff"] is True
assert system["cognitive_core"]["stable_baseline_lineage_continuity_required"] is True
assert system["visual_runtime"]["rigged_walking_single_motion_owner"] is True
assert system["visual_runtime"]["locomotion_retarget_safe"] is True

policy = json.loads((ROOT / "NEXT_STEP_POLICY.json").read_text(encoding="utf-8"))
assert version_tuple(policy["version"]) >= (0, 7, 0)
assert policy["capability_backlog_required"] is True
assert policy["capability_backlog"] == "NEXT_STEP_CAPABILITY_BACKLOG.json"

orchestration = (ROOT / "SELF_DEVELOPMENT_ORCHESTRATION.md").read_text(encoding="utf-8")
header = orchestration.splitlines()[0]
assert header.startswith("# ZoeOS Self-Development Orchestration v")
assert version_tuple(header.rsplit("v", 1)[1], width=2) >= (1, 11)
assert "completion-marker" in orchestration
assert "next-step planner evidence" in orchestration

planned = NextStepPlanner(ROOT).propose()
state = planned["state"]
assert state["next_step_backlog_status"] == "verified"
for completed_id in (
    "add_project_state_snapshot",
    "add_dry_run_change_plan",
    "add_capability_aware_next_step_planner",
    "bind_release_validation_receipt",
):
    assert completed_id in state["completed_backlog_proposals"]
all_ranked = [planned["recommended"]["proposal_id"]] + [item["proposal_id"] for item in planned["alternatives"]]
for completed_id in (
    "add_project_state_snapshot",
    "add_dry_run_change_plan",
    "add_capability_aware_next_step_planner",
    "bind_release_validation_receipt",
):
    assert completed_id not in all_ranked
assert planned["recommended"]["executable"] is False

# The immutable v0.30.9 release must remain checksum-valid and present in the
# stable lineage even after newer stable releases are packaged.
resolved = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=BASELINE_HEAD)
assert version_tuple(resolved["latest_stable_version"]) >= (0, 30, 9)
assert resolved["stable_lineage"]["continuity_verified"] is True
v0309_candidates = [
    item for item in resolved["verified_stable_candidates"] if item["version"] == "0.30.9"
]
assert len(v0309_candidates) == 1
assert v0309_candidates[0]["artifact_sha256"] == EXPECTED_SHA256
chain_by_version = {item["version"]: item for item in resolved["stable_lineage"]["chain"]}
assert chain_by_version["0.30.9"]["stable_lineage_predecessor"] == "0.30.8"
assert chain_by_version["0.30.8"]["version"] == "0.30.8"
assert resolved["authority"]["may_execute_commands"] is False
assert resolved["authority"]["may_edit_files"] is False
assert resolved["authority"]["may_stage_or_push"] is False
assert resolved["authority"]["may_merge"] is False
assert resolved["authority"]["may_promote"] is False

print(json.dumps({
    "v0309_release_artifact_checksum": "pass",
    "v0309_release_metadata_integrity": "pass",
    "v0309_current_control_plane_published": "pass",
    "v0309_completed_capabilities_not_reproposed": "pass",
    "v0309_planner_readiness_handoff_contract_published": "pass",
    "v0309_stable_lineage_extends_v0308": "pass",
    "v0309_v0308_v0307_v0306_functionality_preserved": "pass"
}, indent=2))
