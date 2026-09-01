import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.7"
ARTIFACT = RELEASE / "ZoeOS_v0.30.7_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "c02c1afff647be5ff3a4a3757e60550674d4a7b900fa358b1fd382f15230087a"

assert ARTIFACT.is_file()
assert CHECKSUMS.is_file()
assert CHANGELOG.is_file()
assert not (RELEASE / "PREVALIDATION.txt").exists()
assert not (RELEASE / ".gitkeep").exists()
actual_sha256 = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
listed = CHECKSUMS.read_text(encoding="utf-8").strip().split()
assert listed == [EXPECTED_SHA256, "ZoeOS_v0.30.7_stable_step.json"]
assert actual_sha256 == EXPECTED_SHA256

artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.7"
assert artifact["stable_lineage_predecessor"] == "0.30.5"
assert artifact["stable_lineage_predecessor_sha256"] == "0bfb3e88e94bc3a6db52155d914aba38a91fd7833a163a33e5c2f6f89cc5934d"
assert artifact["repository_baseline_commit_sha"] == "edc7e03c68fbb828ae50d9a7db6213ecd923ef45"
assert artifact["implementation_head_sha"] == "74526146700f76943c793b88d5069273fad54a4a"
assert artifact["validation"]["initial_candidate_run_number"] == 556
assert artifact["validation"]["initial_candidate_result"] == "failure"
assert artifact["validation"]["implementation_run_number"] == 557
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["verified_intervening_work"][0]["version"] == "0.30.6"
assert artifact["verified_intervening_work"][0]["packaged_stable_artifact"] is False

system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert system["version"] == "0.30.7"
assert system["cognitive_core"]["stable_baseline_resolver_component_version"] == "0.30.7"
assert system["cognitive_core"]["stable_baseline_resolution_required_before_self_build"] is True
assert system["cognitive_core"]["repository_head_kept_separate_from_stable_release_identity"] is True
assert system["core_orchestration"]["stable_release_requires_artifact_checksum"] is True
assert system["core_orchestration"]["verified_intervening_work_must_be_preserved"] is True

policy = json.loads((ROOT / "STABLE_BASELINE_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "STABLE_BASELINE_MANIFEST.json").read_text(encoding="utf-8"))
inspection = json.loads((ROOT / "SELF_INSPECTION_MANIFEST.json").read_text(encoding="utf-8"))
orchestration = (ROOT / "SELF_DEVELOPMENT_ORCHESTRATION.md").read_text(encoding="utf-8")
assert policy["version"] == "0.30.7"
assert manifest["version"] == "0.30.7"
assert inspection["version"] == "0.39.0"
assert "Self-Development Orchestration v1.8" in orchestration
assert "Verified Stable Baseline Resolver" in CHANGELOG.read_text(encoding="utf-8")

print(json.dumps({
    "v0307_release_artifact_integrity": "pass",
    "v0307_release_artifact_sha256": actual_sha256,
    "v0307_release_checksum_file_matches": "pass"
}, indent=2))
