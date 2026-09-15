import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.11"
ARTIFACT = RELEASE / "ZoeOS_v0.30.11_stable_step.json"
SUMS = RELEASE / "SHA256SUMS.txt"
EXPECTED_SHA256 = "b0ad4ea2e4105f8a095efbd8c227601edf3ebea844f5c829d404285273486716"
PREDECESSOR_SHA256 = "214fc6e5f73483ce01477b11c710252b6e6eee95a401cae2bc398c65ce92b025"
CORRECTION_COMMIT = "468b2a60a6555608bf5d0430ef93560b10e69a9a"

artifact_bytes = ARTIFACT.read_bytes()
actual_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
assert actual_sha256 == EXPECTED_SHA256
assert SUMS.read_text(encoding="utf-8").strip() == (
    f"{EXPECTED_SHA256}  ZoeOS_v0.30.11_stable_step.json"
)

artifact = json.loads(artifact_bytes)
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.11"
assert artifact["stable_lineage_predecessor"] == "0.30.10"
assert artifact["stable_baseline"]["version"] == "0.30.10"
assert artifact["stable_baseline"]["artifact_sha256"] == PREDECESSOR_SHA256
assert artifact["implementation_head_sha"] == "55c795ffa70c5c678dbf523181516a9665e9f8a6"
assert artifact["validation"]["implementation_run_number"] == 619
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["receipt_valid_for_stable_packaging"] is True
assert artifact["validation"]["packaging_validation_failure_run_number"] == 625
assert "latest_stable_version == 0.30.10" in artifact["validation"]["packaging_validation_failure_reason"]
assert artifact["validation"]["packaging_validation_correction_commit_sha"] == CORRECTION_COMMIT
assert "run 625" in artifact["self_development"]["packaging_validation_correction"]
assert artifact["validation"]["release_head_requires_revalidation"] is True

predecessor = ROOT / artifact["stable_baseline"]["artifact"]
assert predecessor.is_file()
assert hashlib.sha256(predecessor.read_bytes()).hexdigest() == PREDECESSOR_SHA256
predecessor_payload = json.loads(predecessor.read_text(encoding="utf-8"))
assert predecessor_payload["version"] == "0.30.10"

receipt_path = ROOT / artifact["validation"]["implementation_receipt"]
receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
assert receipt["fingerprint_sha256"] == artifact["validation"]["implementation_receipt_fingerprint_sha256"]
assert receipt["candidate_head_sha"] == artifact["implementation_head_sha"]
assert receipt["validated_successfully"] is True

verification_path = ROOT / artifact["validation"]["receipt_verification"]
verification = json.loads(verification_path.read_text(encoding="utf-8"))
assert verification["fingerprint_sha256"] == artifact["validation"]["receipt_verification_fingerprint_sha256"]
assert verification["valid_for_stable_packaging"] is True
assert verification["blockers"] == []

for evidence in (receipt, verification):
    authority = evidence["authority"]
    assert authority["may_execute_commands"] is False
    assert authority["may_edit_files"] is False
    assert authority["may_stage_or_push"] is False
    assert authority["may_merge"] is False
    assert authority["may_promote"] is False

print(json.dumps({
    "v03011_stable_artifact_checksum_exact": "pass",
    "v03011_stable_predecessor_checksum_exact": "pass",
    "v03011_implementation_receipt_bound": "pass",
    "v03011_receipt_verification_bound": "pass",
    "v03011_packaging_validation_failure_learned": "pass",
    "v03011_release_head_requires_revalidation": "pass",
    "v03011_release_evidence_has_no_execution_authority": "pass"
}, indent=2))
