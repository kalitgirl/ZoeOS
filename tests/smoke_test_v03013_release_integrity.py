import hashlib
import json
from pathlib import Path

from zoeos_integration.next_step_capabilities import inspect_capability_backlog
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.13"
ARTIFACT = RELEASE / "ZoeOS_v0.30.13_stable_step.json"
SUMS = RELEASE / "SHA256SUMS.txt"
EXPECTED_SHA256 = "ede0e4a23040e151f744c1c39e96c3afad072fe34399538f6ac0ca6bca49ea37"
PREDECESSOR_SHA256 = "6f0df3cbabc2f5bf28ac9e604d437872923def00821055571e8bdeba35cc19f4"
IMPLEMENTATION_HEAD = "059d90e63b0ede23794fa3b3b022e5a722ecf2f8"

artifact_bytes = ARTIFACT.read_bytes()
actual_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
assert actual_sha256 == EXPECTED_SHA256
assert SUMS.read_text(encoding="utf-8").strip() == (
    f"{EXPECTED_SHA256}  ZoeOS_v0.30.13_stable_step.json"
)

artifact = json.loads(artifact_bytes)
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.13"
assert artifact["name"] == "Evidence-Aware Capability Completion"
assert artifact["stable_lineage_predecessor"] == "0.30.12"
assert artifact["stable_baseline"]["version"] == "0.30.12"
assert artifact["stable_baseline"]["artifact_sha256"] == PREDECESSOR_SHA256
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_number"] == 639
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["improvement"]["authority"] == "advisory_inspection_only"
assert artifact["self_development"]["capability_backlog_version"] == "1.1.0"
assert artifact["self_development"]["completion_evidence_policy_version"] == "1.0.0"
assert artifact["self_development"]["change_impact_policy_version"] == "1.2.0"
assert artifact["self_development"]["execution_authority_added"] is False

predecessor = ROOT / artifact["stable_baseline"]["artifact"]
assert predecessor.is_file()
assert hashlib.sha256(predecessor.read_bytes()).hexdigest() == PREDECESSOR_SHA256

manifest = json.loads((ROOT / "NEXT_STEP_COMPLETION_EVIDENCE_MANIFEST.json").read_text(encoding="utf-8"))
assert manifest["schema"] == "zoeos.next-step-completion-evidence-manifest.v1"
assert manifest["component"] == "CapabilityCompletionEvidence"
assert tuple(int(part) for part in manifest["version"].split(".")) >= (0, 30, 13)

policy = json.loads((ROOT / "NEXT_STEP_COMPLETION_EVIDENCE_POLICY.json").read_text(encoding="utf-8"))
assert policy["schema"] == "zoeos.next-step-completion-evidence-policy.v1"
assert tuple(int(part) for part in policy["version"].split(".")) >= (1, 0, 0)

backlog = json.loads((ROOT / "NEXT_STEP_CAPABILITY_BACKLOG.json").read_text(encoding="utf-8"))
assert tuple(int(part) for part in backlog["version"].split(".")) >= (1, 1, 0)
state = inspect_capability_backlog(ROOT)
assert state["status"] == "verified"
completed_ids = {item["proposal_id"] for item in state["completed"]}
assert "verify_capability_completion_evidence" in completed_ids

resolved = resolve_verified_stable_baseline(ROOT)
assert tuple(int(part) for part in resolved["latest_stable_version"].split(".")) >= (0, 30, 13)
lineage_versions = {item["version"] for item in resolved["stable_lineage"]["chain"]}
assert "0.30.13" in lineage_versions

for evidence in (manifest, policy):
    authority = evidence["authority"]
    assert authority["may_execute_commands"] is False
    assert authority["may_edit_files"] is False
    assert authority["may_stage_or_push"] is False
    assert authority["may_merge"] is False
    assert authority["may_promote"] is False

print(json.dumps({
    "v03013_stable_artifact_checksum_exact": "pass",
    "v03013_stable_predecessor_checksum_exact": "pass",
    "v03013_implementation_validation_bound": "pass",
    "v03013_completion_evidence_manifest_bound": "pass",
    "v03013_completion_evidence_policy_bound": "pass",
    "v03013_capability_completion_semantically_verified": "pass",
    "v03013_stable_lineage_contains_release": "pass",
    "v03013_release_head_requires_revalidation": "pass",
    "v03013_release_evidence_has_no_execution_authority": "pass"
}, indent=2))
