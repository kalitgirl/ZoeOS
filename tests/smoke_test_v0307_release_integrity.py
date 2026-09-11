import hashlib
import json
from pathlib import Path

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.7"
ARTIFACT = RELEASE / "ZoeOS_v0.30.7_stable_step.json"
CHECKSUM = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.txt"
EXPECTED_SHA256 = "ce39b687d754f74fbd5e250192595ea31b3e790a98f3ef293337a7980131f3e3"
BASELINE_HEAD = "83b46cb11d16eae2568eb760e8d5baad7354d171"
IMPLEMENTATION_HEAD = "25972f789131b94d44e7f86008425b763410a414"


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
assert artifact["version"] == "0.30.7"
assert artifact["stable_lineage_predecessor"] == "0.30.6"
assert artifact["repository_baseline_commit_sha"] == BASELINE_HEAD
assert artifact["implementation_head_sha"] == IMPLEMENTATION_HEAD
assert artifact["validation"]["implementation_run_number"] == 577
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True

system = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(system["version"]) >= (0, 30, 7)
assert version_tuple(system["cognitive_core"]["stable_baseline_resolver_component_version"]) >= (0, 30, 7)
assert system["cognitive_core"]["self_build_readiness_binds_stable_baseline_evidence"] is True
assert system["cognitive_core"]["readiness_verifier_revalidates_stable_baseline_evidence"] is True
assert system["visual_runtime"]["rigged_walking_single_motion_owner"] is True
assert system["visual_runtime"]["locomotion_retarget_safe"] is True
assert system["interface"]["avatar_locomotion_transition_guard"] is True

inspection = json.loads((ROOT / "SELF_INSPECTION_MANIFEST.json").read_text(encoding="utf-8"))
assert version_tuple(inspection["version"]) >= (0, 40, 0)
assert "STABLE_BASELINE_POLICY.json" in inspection["inspect_before_change"]
assert "STABLE_BASELINE_MANIFEST.json" in inspection["inspect_before_change"]
assert "AVATAR_LOCOMOTION_POLICY.json" in inspection["inspect_before_change"]
assert "v0307_readiness_binds_stable_baseline" in inspection["required_validation"]
assert "v0306_locomotion_guard_preserves_single_motion_owner" in inspection["required_validation"]

orchestration = (ROOT / "SELF_DEVELOPMENT_ORCHESTRATION.md").read_text(encoding="utf-8")
header = orchestration.splitlines()[0]
assert header.startswith("# ZoeOS Self-Development Orchestration v")
assert version_tuple(header.rsplit("v", 1)[1], width=2) >= (1, 9)
assert "Resolve the newest packaged ZoeOS stable baseline" in orchestration
assert "preserve one gait owner" in orchestration

for control in (
    "STABLE_BASELINE_POLICY.json",
    "STABLE_BASELINE_MANIFEST.json",
    "STABLE_BASELINE_README.md",
    "STABLE_BASELINE_INTEGRATION.json",
):
    assert (ROOT / control).is_file()

resolved = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=BASELINE_HEAD)
assert version_tuple(resolved["latest_stable_version"]) >= (0, 30, 7)
assert resolved["stable_lineage"]["continuity_verified"] is True
assert resolved["current_repository_commit_sha"] == BASELINE_HEAD
assert resolved["authority"]["may_execute_commands"] is False
assert resolved["authority"]["may_edit_files"] is False
assert resolved["authority"]["may_stage_or_push"] is False
assert resolved["authority"]["may_merge"] is False
assert resolved["authority"]["may_promote"] is False

print(json.dumps({
    "v0307_release_artifact_checksum": "pass",
    "v0307_release_metadata_integrity": "pass",
    "v0307_current_control_plane_published": "pass",
    "v0307_v0306_locomotion_preserved": "pass",
    "v0307_resolver_selects_packaged_release": "pass"
}, indent=2))
