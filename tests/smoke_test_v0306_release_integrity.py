import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.6"
ARTIFACT = RELEASE / "ZoeOS_v0.30.6_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "f8142d2c9b6cdda20b8e282113dbb37211c283d4b05cb67f316f3114056e4657"


def version_tuple(value: str) -> tuple[int, int, int]:
    parts = [int(part) for part in value.split(".")]
    return tuple((parts + [0, 0, 0])[:3])


assert ARTIFACT.is_file()
assert CHECKSUMS.is_file()
assert CHANGELOG.is_file()
actual_sha256 = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
listed = CHECKSUMS.read_text(encoding="utf-8").strip().split()
assert listed == [EXPECTED_SHA256, "ZoeOS_v0.30.6_stable_step.json"]
assert actual_sha256 == EXPECTED_SHA256

artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.6"
assert artifact["stable_lineage_predecessor"] == "0.30.5"
assert artifact["repository_baseline_commit_sha"] == "edc7e03c68fbb828ae50d9a7db6213ecd923ef45"
assert artifact["implementation_head_sha"] == "30f52f92fbc8d8bd7f84e72745a98ae2f1dad1e1"
assert artifact["validation"]["implementation_run_number"] == 572
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["self_development"]["verified_failure_learning"]["failed_run_number"] == 571
assert artifact["self_development"]["verified_failure_learning"]["successful_followup_run_number"] == 572

# Current control-plane versions are compatibility floors so this historical
# release-integrity test will not block later verified ZoeOS upgrades.
system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
inspection = json.loads((ROOT / "SELF_INSPECTION_MANIFEST.json").read_text(encoding="utf-8"))
policy = json.loads((ROOT / "AVATAR_LOCOMOTION_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "AVATAR_LOCOMOTION_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(system["version"]) >= version_tuple("0.30.6")
assert system["interface"]["avatar_locomotion_transition_guard"] is True
assert system["visual_runtime"]["rigged_walking_single_motion_owner"] is True
assert system["visual_runtime"]["locomotion_retarget_safe"] is True
assert system["visual_runtime"]["locomotion_phantom_gait_cleanup"] is True
assert version_tuple(inspection["version"]) >= version_tuple("0.39.0")
assert version_tuple(policy["version"]) >= version_tuple("0.30.6")
assert version_tuple(manifest["version"]) >= version_tuple("0.30.6")
assert "Transition-Aware Avatar Locomotion Retarget Guard" in CHANGELOG.read_text(encoding="utf-8")

print(json.dumps({
    "v0306_release_artifact_integrity": "pass",
    "v0306_release_artifact_sha256": actual_sha256,
    "v0306_release_checksum_file_matches": "pass",
    "v0306_release_controls_are_upgrade_safe": "pass"
}, indent=2))
