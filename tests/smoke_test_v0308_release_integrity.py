import hashlib
import json
from pathlib import Path

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.8"
ARTIFACT = RELEASE / "ZoeOS_v0.30.8_stable_step.json"
CHECKSUM = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "1566b9fd96a319b195f5daae4d183c9e97b6764a6d94bc9b16e8962581c61c72"
BASELINE_HEAD = "cc6b999c03a1828a463dd19215b30d692f227538"
IMPLEMENTATION_HEAD = "a56801506cbe3f34c22c51b022e0f9005cd4c0a6"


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
assert artifact["version"] == "0.30.8"
assert artifact["stable_lineage_predecessor"] == "0.30.7"
assert artifact["repository_baseline_commit_sha"] == BASELINE_HEAD
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_number"] == 590
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True

system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(system["version"]) >= (0, 30, 8)
assert version_tuple(system["cognitive_core"]["stable_baseline_resolver_component_version"]) >= (0, 30, 8)
assert system["cognitive_core"]["stable_baseline_lineage_continuity_required"] is True
assert system["cognitive_core"]["stable_baseline_referenced_predecessor_integrity_required"] is True
assert system["cognitive_core"]["stable_baseline_skipped_verified_candidate_rejected"] is True
assert system["cognitive_core"]["stable_lineage_drift_blocks_handoff"] is True
assert system["cognitive_core"]["self_build_readiness_binds_stable_baseline_evidence"] is True
assert system["cognitive_core"]["readiness_verifier_revalidates_stable_baseline_evidence"] is True
assert system["visual_runtime"]["rigged_walking_single_motion_owner"] is True
assert system["visual_runtime"]["locomotion_retarget_safe"] is True

inspection = json.loads((ROOT / "SELF_INSPECTION_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(inspection["version"]) >= (0, 41, 0)
for check in (
    "v0308_current_stable_lineage_continuity_verified",
    "v0308_referenced_invalid_predecessor_rejected",
    "v0308_skipped_verified_stable_rejected",
    "v0308_lineage_resolution_deterministic",
):
    assert check in inspection["required_validation"]

policy = json.loads((ROOT / "STABLE_BASELINE_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "STABLE_BASELINE_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(policy["version"]) >= (0, 30, 8)
assert version_tuple(manifest["version"]) >= (0, 30, 8)
assert policy["rules"]["referenced_lineage_predecessor_must_be_integrity_valid"] is True
assert policy["rules"]["declared_lineage_may_not_skip_intervening_verified_stable_candidate"] is True

orchestration = (ROOT / "SELF_DEVELOPMENT_ORCHESTRATION.md").read_text(encoding="utf-8")
header = orchestration.splitlines()[0]
assert header.startswith("# ZoeOS Self-Development Orchestration v")
assert version_tuple(header.rsplit("v", 1)[1], width=2) >= (1, 10)
assert "verify the checksum-backed predecessor lineage" in orchestration
assert "stable-lineage continuity" in orchestration

resolved = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=BASELINE_HEAD)
assert version_tuple(resolved["latest_stable_version"]) >= (0, 30, 8)
assert resolved["stable_lineage"]["continuity_verified"] is True
chain = resolved["stable_lineage"]["chain"]
versions = [item["version"] for item in chain]
assert "0.30.8" in versions
v0308 = chain[versions.index("0.30.8")]
assert v0308["artifact_sha256"] == EXPECTED_SHA256
assert v0308["stable_lineage_predecessor"] == "0.30.7"
assert len(resolved["stable_lineage"]["fingerprint_sha256"]) == 64
assert resolved["current_repository_commit_sha"] == BASELINE_HEAD
assert resolved["authority"]["may_execute_commands"] is False
assert resolved["authority"]["may_edit_files"] is False
assert resolved["authority"]["may_stage_or_push"] is False
assert resolved["authority"]["may_merge"] is False
assert resolved["authority"]["may_promote"] is False

print(json.dumps({
    "v0308_release_artifact_checksum": "pass",
    "v0308_release_metadata_integrity": "pass",
    "v0308_current_control_plane_compatible": "pass",
    "v0308_stable_lineage_packaged": "pass",
    "v0308_v0307_and_v0306_functionality_preserved": "pass"
}, indent=2))
