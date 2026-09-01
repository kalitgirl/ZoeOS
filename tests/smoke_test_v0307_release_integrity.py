import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.7"
ARTIFACT = RELEASE / "ZoeOS_v0.30.7_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "1fc2aa3c39ae939efe21e307a3bdae3ca080928684e9ff36195845f2c0215907"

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
assert artifact["implementation_head_sha"] == "b8d4502a314e5f0fe18ed5a3d0ea5f14ef73e355"
assert artifact["validation"]["initial_candidate_run_number"] == 556
assert artifact["validation"]["initial_candidate_result"] == "failure"
assert artifact["validation"]["implementation_run_number"] == 569
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["verified_intervening_work"][0]["version"] == "0.30.6"
assert artifact["verified_intervening_work"][0]["packaged_stable_artifact"] is False
assert "zoeos_integration/self_build_readiness.py" in artifact["release_files"]
assert "zoeos_integration/self_build_readiness_verifier.py" in artifact["release_files"]

system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert system["version"] == "0.30.7"
assert system["cognitive_core"]["stable_baseline_resolver_component_version"] == "0.30.7"
assert system["cognitive_core"]["stable_baseline_resolution_required_before_self_build"] is True
assert system["cognitive_core"]["repository_head_kept_separate_from_stable_release_identity"] is True
assert system["cognitive_core"]["self_build_readiness_binds_stable_baseline_evidence"] is True
assert system["cognitive_core"]["readiness_verifier_revalidates_stable_baseline_evidence"] is True
assert system["cognitive_core"]["stable_baseline_evidence_drift_blocks_handoff"] is True
assert system["core_orchestration"]["stable_release_requires_artifact_checksum"] is True
assert system["core_orchestration"]["verified_intervening_work_must_be_preserved"] is True

policy = json.loads((ROOT / "STABLE_BASELINE_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "STABLE_BASELINE_MANIFEST.json").read_text(encoding="utf-8"))
inspection = json.loads((ROOT / "SELF_INSPECTION_MANIFEST.json").read_text(encoding="utf-8"))
orchestration = (ROOT / "SELF_DEVELOPMENT_ORCHESTRATION.md").read_text(encoding="utf-8")
assert policy["version"] == "0.30.7"
assert policy["rules"]["bind_evidence_into_self_build_readiness_when_declared"] is True
assert policy["rules"]["recompute_bound_evidence_at_readiness_handoff"] is True
assert policy["rules"]["stable_artifact_or_checksum_symlink_rejected"] is True
assert manifest["version"] == "0.30.7"
assert manifest["readiness_binding"] == "zoeos_integration.self_build_readiness:build_self_build_readiness"
assert manifest["handoff_revalidation"] == "zoeos_integration.self_build_readiness_verifier:verify_self_build_readiness"
assert inspection["version"] == "0.39.0"
assert "v0307_readiness_binds_stable_baseline" in inspection["required_validation"]
assert "v0307_dangling_stable_symlink_rejected" in inspection["required_validation"]
assert "Self-Development Orchestration v1.8" in orchestration
assert "Verified Stable Baseline Resolver" in CHANGELOG.read_text(encoding="utf-8")

print(json.dumps({
    "v0307_release_artifact_integrity": "pass",
    "v0307_release_artifact_sha256": actual_sha256,
    "v0307_release_checksum_file_matches": "pass"
}, indent=2))
