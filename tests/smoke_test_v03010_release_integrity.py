import hashlib
import json
from pathlib import Path

from zoeos_integration.next_step_planner import NextStepPlanner
from zoeos_integration.release_validation_receipt import verify_release_validation_receipt_file
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.10"
ARTIFACT = RELEASE / "ZoeOS_v0.30.10_stable_step.json"
CHECKSUM = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
RECEIPT = RELEASE / "IMPLEMENTATION_VALIDATION_RECEIPT.json"
VERIFICATION = RELEASE / "IMPLEMENTATION_VALIDATION_RECEIPT_VERIFICATION.json"
EXPECTED_SHA256 = "214fc6e5f73483ce01477b11c710252b6e6eee95a401cae2bc398c65ce92b025"
BASELINE_HEAD = "c24d66ec000a1e68fe964c5149aab99486aabd75"
IMPLEMENTATION_HEAD = "7523e19a0ce07397db0b12b0355e61e24a64d9c4"
RECEIPT_FINGERPRINT = "fcffbe0d089467a4d26caafbf5780ad451223bed555d7888b71f0a6ee40fe342"
VERIFICATION_FINGERPRINT = "b523db95f2c4eaeb2fda51fd79b7c8338961b3faf58d052df58fa748544d0db6"
PACKAGING_FAILURE_RUN = 613
PACKAGING_CORRECTION_COMMIT = "c3a0b3032d148bcb6c63e3cc3dbe449534cae7ca"


def version_tuple(value: str, width: int = 3) -> tuple[int, ...]:
    parts = tuple(int(part) for part in value.split("."))
    return parts + (0,) * max(0, width - len(parts))


for path in (ARTIFACT, CHECKSUM, CHANGELOG, RECEIPT, VERIFICATION):
    assert path.is_file(), path
assert hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() == EXPECTED_SHA256
assert CHECKSUM.read_text(encoding="utf-8").strip() == f"{EXPECTED_SHA256}  {ARTIFACT.name}"
assert CHANGELOG.read_text(encoding="utf-8").strip()

artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
stored_verification = json.loads(VERIFICATION.read_text(encoding="utf-8"))
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.10"
assert artifact["stable_lineage_predecessor"] == "0.30.9"
assert artifact["repository_baseline_commit_sha"] == BASELINE_HEAD
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_id"] == 33955445441
assert artifact["validation"]["implementation_run_number"] == 607
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["implementation_receipt_fingerprint_sha256"] == RECEIPT_FINGERPRINT
assert artifact["validation"]["receipt_verification_fingerprint_sha256"] == VERIFICATION_FINGERPRINT
assert artifact["validation"]["receipt_valid_for_stable_packaging"] is True
assert artifact["validation"]["packaging_validation_failure_run_number"] == PACKAGING_FAILURE_RUN
assert artifact["validation"]["packaging_validation_correction_commit_sha"] == PACKAGING_CORRECTION_COMMIT
assert "latest_stable_version == 0.30.9" in artifact["validation"]["packaging_validation_failure_reason"]
assert "Packaged-head validation run 613" in artifact["self_development"]["packaging_validation_correction"]
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["improvement"]["authority"] == "advisory_evidence_only"

assert receipt["candidate_head_sha"] == IMPLEMENTATION_HEAD
assert receipt["workflow_run_id"] == 33955445441
assert receipt["workflow_run_number"] == 607
assert receipt["status"] == "completed"
assert receipt["conclusion"] == "success"
assert receipt["fingerprint_sha256"] == RECEIPT_FINGERPRINT

verification = verify_release_validation_receipt_file(
    ROOT,
    "releases/v0.30.10/IMPLEMENTATION_VALIDATION_RECEIPT.json",
    expected_candidate_head_sha=IMPLEMENTATION_HEAD,
    expected_repository="kalitgirl/ZoeOS",
    expected_workflow_name="ZoeOS runtime validation",
)
assert verification == stored_verification
assert verification["valid_for_stable_packaging"] is True
assert verification["fingerprint_sha256"] == VERIFICATION_FINGERPRINT
assert verification["blockers"] == []

policy = json.loads((ROOT / "RELEASE_VALIDATION_RECEIPT_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "RELEASE_VALIDATION_RECEIPT_MANIFEST.json").read_text(encoding="utf-8"))
assert policy["schema"] == "zoeos.release-validation-receipt-policy.v1"
assert policy["required_status"] == "completed"
assert policy["required_conclusion"] == "success"
assert policy["authority"]["may_promote"] is False
assert manifest["component"] == "ReleaseValidationReceipt"
assert manifest["authority"]["may_query_ci"] is False
assert manifest["authority"]["may_execute_commands"] is False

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
assert "bind_release_validation_receipt" not in all_ranked
assert planned["recommended"]["executable"] is False

# The immutable v0.30.10 release must remain checksum-valid and present in the
# lineage after later checksum-verified stable descendants are packaged.
resolved = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=BASELINE_HEAD)
assert version_tuple(resolved["latest_stable_version"]) >= (0, 30, 10)
assert resolved["stable_lineage"]["continuity_verified"] is True
v03010_candidates = [
    item for item in resolved["verified_stable_candidates"] if item["version"] == "0.30.10"
]
assert len(v03010_candidates) == 1
assert v03010_candidates[0]["artifact_sha256"] == EXPECTED_SHA256
chain_by_version = {item["version"]: item for item in resolved["stable_lineage"]["chain"]}
assert chain_by_version["0.30.10"]["stable_lineage_predecessor"] == "0.30.9"
assert chain_by_version["0.30.9"]["version"] == "0.30.9"
assert resolved["authority"]["may_promote"] is False

print(json.dumps({
    "v03010_stable_artifact_checksum": "pass",
    "v03010_receipt_bound_to_successful_implementation_run": "pass",
    "v03010_receipt_reverified_before_packaging": "pass",
    "v03010_receipt_and_verification_fingerprints_match_release": "pass",
    "v03010_packaging_failure_correction_recorded": "pass",
    "v03010_receipt_capability_completed_not_reproposed": "pass",
    "v03010_stable_lineage_extends_v0309": "pass",
    "v03010_final_packaged_head_still_requires_repository_validation": "pass",
    "v03010_existing_functionality_preserved": "pass"
}, indent=2))
