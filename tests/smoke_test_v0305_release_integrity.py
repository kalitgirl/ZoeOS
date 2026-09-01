import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.5"
ARTIFACT = RELEASE / "ZoeOS_v0.30.5_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "0bfb3e88e94bc3a6db52155d914aba38a91fd7833a163a33e5c2f6f89cc5934d"


def version_tuple(value: str) -> tuple[int, int, int]:
    parts = [int(part) for part in value.split(".")]
    return tuple((parts + [0, 0, 0])[:3])


assert ARTIFACT.is_file()
assert CHECKSUMS.is_file()
assert CHANGELOG.is_file()
actual_sha256 = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
listed = CHECKSUMS.read_text(encoding="utf-8").strip().split()
assert listed == [EXPECTED_SHA256, "ZoeOS_v0.30.5_stable_step.json"]
assert actual_sha256 == EXPECTED_SHA256

artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.30.5"
assert artifact["stable_lineage_predecessor"] == "0.30.4"
assert artifact["repository_baseline_commit_sha"] == "70086dcf1fe5fe8a964988139cd9e68a7664a2e3"
assert artifact["implementation_head_sha"] == "00a29fac998804dd2004baa376c7258cad3397a4"
assert artifact["validation"]["implementation_run_number"] == 549
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True

# This historical release test owns v0.30.5 minimum compatibility, not the
# exact version of the currently active ZoeOS control plane. Newer verified
# releases must not be blocked by stale exact pins here.
system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(system["version"]) >= (0, 30, 5)
assert version_tuple(system["cognitive_core"]["self_build_readiness_component_version"]) >= (0, 30, 4)
assert version_tuple(system["cognitive_core"]["self_build_readiness_verifier_component_version"]) >= (0, 30, 5)
assert system["cognitive_core"]["readiness_verifier_revalidates_versioned_skill_evidence"] is True
assert system["cognitive_core"]["readiness_versioned_skill_evidence_drift_blocks_handoff"] is True

verifier_policy = json.loads((ROOT / "SELF_BUILD_READINESS_VERIFIER_POLICY.json").read_text(encoding="utf-8"))
verifier_manifest = json.loads((ROOT / "SELF_BUILD_READINESS_VERIFIER_MANIFEST.json").read_text(encoding="utf-8"))
inspection = json.loads((ROOT / "SELF_INSPECTION_MANIFEST.json").read_text(encoding="utf-8"))
assert verifier_policy["version"] == "0.30.5"
assert verifier_manifest["version"] == "0.30.5"
assert version_tuple(inspection["version"]) >= (0, 38, 0)
assert "Readiness-Bound Versioned-Skill Evidence Revalidation" in CHANGELOG.read_text(encoding="utf-8")

print(json.dumps({"v0305_release_artifact_integrity": "pass"}, indent=2))
