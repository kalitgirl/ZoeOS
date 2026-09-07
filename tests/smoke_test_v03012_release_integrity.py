import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.12"
ARTIFACT = RELEASE / "ZoeOS_v0.30.12_stable_step.json"
SUMS = RELEASE / "SHA256SUMS.txt"
EXPECTED_SHA256 = "6f0df3cbabc2f5bf28ac9e604d437872923def00821055571e8bdeba35cc19f4"
PREDECESSOR_SHA256 = "b0ad4ea2e4105f8a095efbd8c227601edf3ebea844f5c829d404285273486716"
IMPLEMENTATION_HEAD = "1cd5ee7d098a93fe91e50ade83b9ae70052fd872"

artifact_bytes = ARTIFACT.read_bytes()
actual_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
assert actual_sha256 == EXPECTED_SHA256
assert SUMS.read_text(encoding="utf-8").strip() == (
    f"{EXPECTED_SHA256}  ZoeOS_v0.30.12_stable_step.json"
)

artifact = json.loads(artifact_bytes)
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.12"
assert artifact["name"] == "Change-Impact Evidence Seal"
assert artifact["stable_lineage_predecessor"] == "0.30.11"
assert artifact["stable_baseline"]["version"] == "0.30.11"
assert artifact["stable_baseline"]["artifact_sha256"] == PREDECESSOR_SHA256
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_number"] == 631
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["receipt_valid_for_stable_packaging"] is True
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["improvement"]["authority"] == "advisory_validation_only"
assert artifact["self_development"]["change_impact_policy_version"] == "1.1.0"
assert artifact["self_development"]["change_impact_seal_policy_version"] == "1.0.0"

predecessor = ROOT / artifact["stable_baseline"]["artifact"]
assert predecessor.is_file()
assert hashlib.sha256(predecessor.read_bytes()).hexdigest() == PREDECESSOR_SHA256
predecessor_payload = json.loads(predecessor.read_text(encoding="utf-8"))
assert predecessor_payload["version"] == "0.30.11"

receipt_path = ROOT / artifact["validation"]["implementation_receipt"]
receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
assert receipt["fingerprint_sha256"] == artifact["validation"]["implementation_receipt_fingerprint_sha256"]
assert receipt["candidate_head_sha"] == IMPLEMENTATION_HEAD
assert receipt["validated_successfully"] is True
assert receipt["workflow_run_number"] == 631

verification_path = ROOT / artifact["validation"]["receipt_verification"]
verification = json.loads(verification_path.read_text(encoding="utf-8"))
assert verification["fingerprint_sha256"] == artifact["validation"]["receipt_verification_fingerprint_sha256"]
assert verification["valid_for_stable_packaging"] is True
assert verification["blockers"] == []

manifest = json.loads((ROOT / "CHANGE_IMPACT_SEAL_MANIFEST.json").read_text(encoding="utf-8"))
assert manifest["version"] == "0.30.12"
assert manifest["implementation"] == "zoeos_integration/change_impact_seal.py"
policy = json.loads((ROOT / "CHANGE_IMPACT_POLICY.json").read_text(encoding="utf-8"))
assert tuple(int(part) for part in policy["version"].split(".")) >= (1, 1, 0)
assert any(rule["rule_id"] == "change_impact_seal_contract" for rule in policy["rules"])

for evidence in (receipt, verification, manifest):
    authority = evidence["authority"]
    assert authority["may_execute_commands"] is False
    assert authority["may_edit_files"] is False
    assert authority["may_stage_or_push"] is False
    assert authority["may_merge"] is False
    assert authority["may_promote"] is False

print(json.dumps({
    "v03012_stable_artifact_checksum_exact": "pass",
    "v03012_stable_predecessor_checksum_exact": "pass",
    "v03012_implementation_receipt_bound": "pass",
    "v03012_receipt_verification_bound": "pass",
    "v03012_change_impact_seal_manifest_bound": "pass",
    "v03012_change_impact_policy_floor_bound": "pass",
    "v03012_release_head_requires_revalidation": "pass",
    "v03012_release_evidence_has_no_execution_authority": "pass"
}, indent=2))
