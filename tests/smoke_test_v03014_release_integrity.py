import hashlib
import json
from pathlib import Path

from zoeos_integration.next_step_capabilities import inspect_capability_backlog
from zoeos_integration.next_step_proposal import verify_next_step_proposal
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.14"
ARTIFACT = RELEASE / "ZoeOS_v0.30.14_stable_step.json"
SUMS = RELEASE / "SHA256SUMS.txt"
EXPECTED_SHA256 = "098ccc4887b7cafe11edcb3e0305a067725281d7035e07ee39caeef3f5641fa1"
PREDECESSOR_SHA256 = "ede0e4a23040e151f744c1c39e96c3afad072fe34399538f6ac0ca6bca49ea37"
IMPLEMENTATION_HEAD = "3391f665e3d7b1d7fcd3804fb00e185ec32b4ae2"

artifact_bytes = ARTIFACT.read_bytes()
actual_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
assert actual_sha256 == EXPECTED_SHA256
assert SUMS.read_text(encoding="utf-8").strip() == (
    f"{EXPECTED_SHA256}  ZoeOS_v0.30.14_stable_step.json"
)

artifact = json.loads(artifact_bytes)
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.14"
assert artifact["name"] == "Freshness-Bound Next-Step Proposal Materialization"
assert artifact["stable_lineage_predecessor"] == "0.30.13"
assert artifact["stable_baseline"]["version"] == "0.30.13"
assert artifact["stable_baseline"]["artifact_sha256"] == PREDECESSOR_SHA256
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_number"] == 648
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["validation_learning"]["failed_run_number"] == 644
assert artifact["improvement"]["authority"] == "advisory_materialization_only"
assert artifact["self_development"]["capability_backlog_version"] == "1.2.0"
assert artifact["self_development"]["proposal_policy_version"] == "1.0.0"
assert artifact["self_development"]["change_impact_policy_version"] == "1.3.0"
assert artifact["self_development"]["execution_authority_added"] is False

predecessor = ROOT / artifact["stable_baseline"]["artifact"]
assert predecessor.is_file()
assert hashlib.sha256(predecessor.read_bytes()).hexdigest() == PREDECESSOR_SHA256

manifest = json.loads((ROOT / "NEXT_STEP_PROPOSAL_MANIFEST.json").read_text(encoding="utf-8"))
assert manifest["schema"] == "zoeos.next-step-proposal-manifest.v1"
assert manifest["component"] == "FreshNextStepProposal"
assert tuple(int(part) for part in manifest["version"].split(".")) >= (0, 30, 14)

policy = json.loads((ROOT / "NEXT_STEP_PROPOSAL_POLICY.json").read_text(encoding="utf-8"))
assert policy["schema"] == "zoeos.next-step-proposal-policy.v1"
assert tuple(int(part) for part in policy["version"].split(".")) >= (1, 0, 0)
assert policy["output_file"] == "NEXT_STEP_PROPOSAL.json"

proposal_verification = verify_next_step_proposal(ROOT)
assert proposal_verification["ok"] is True
# Historical evidence stays immutable; a later release may change the live backlog.
assert artifact["self_development"]["materialized_proposal_fingerprint_sha256"] == "90534a08637003200bb21bd111538ccc195de99cbab0c05a1fcb21ce837187f7"
assert artifact["self_development"]["planner_evidence_fingerprint_sha256"] == "928c484d3ad388a50d75c5cc7c9036b1f9e96981a2c5303dc016a82734460a9e"
assert artifact["self_development"]["next_advisory_proposal"] == "inspect_next_uncovered_validation_gap"
# verify_next_step_proposal above still recomputes and verifies the CURRENT plan.

backlog = json.loads((ROOT / "NEXT_STEP_CAPABILITY_BACKLOG.json").read_text(encoding="utf-8"))
assert tuple(int(part) for part in backlog["version"].split(".")) >= (1, 2, 0)
state = inspect_capability_backlog(ROOT)
assert state["status"] == "verified"
completed_ids = {item["proposal_id"] for item in state["completed"]}
pending_ids = {item["proposal_id"] for item in state["pending"]}
assert "materialize_fresh_next_step_proposal" in completed_ids
assert "materialize_fresh_next_step_proposal" not in pending_ids

resolved = resolve_verified_stable_baseline(ROOT)
assert tuple(int(part) for part in resolved["latest_stable_version"].split(".")) >= (0, 30, 14)
lineage_versions = {item["version"] for item in resolved["stable_lineage"]["chain"]}
assert "0.30.14" in lineage_versions
assert "0.30.13" in lineage_versions

for evidence in (manifest, policy, proposal_verification):
    authority = evidence["authority"]
    assert authority["may_execute_commands"] is False
    assert authority["may_edit_files"] is False
    assert authority["may_stage_or_push"] is False
    assert authority["may_merge"] is False
    assert authority["may_promote"] is False

print(json.dumps({
    "v03014_stable_artifact_checksum_exact": "pass",
    "v03014_stable_predecessor_checksum_exact": "pass",
    "v03014_implementation_validation_bound": "pass",
    "v03014_failed_validation_learning_recorded": "pass",
    "v03014_materialized_proposal_is_fresh": "pass",
    "v03014_capability_semantically_completed": "pass",
    "v03014_stable_lineage_contains_release": "pass",
    "v03014_release_head_requires_revalidation": "pass",
    "v03014_release_evidence_has_no_execution_authority": "pass"
}, indent=2))
