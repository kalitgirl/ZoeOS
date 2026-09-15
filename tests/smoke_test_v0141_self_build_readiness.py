import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.self_build_readiness import (
    SelfBuildReadinessError,
    build_self_build_readiness,
)

BASELINE = "6889359087146090cde4c948c5f921b64f387ca2"
project = Path(tempfile.mkdtemp()) / "project"
project.mkdir()
(project / "SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change": ["CONTROL.json"],
    "required_validation": ["smoke"]
}), encoding="utf-8")
(project / "CONTROL.json").write_text("{}\n", encoding="utf-8")

first = build_self_build_readiness(project, system_version="0.14.1", baseline_commit_sha=BASELINE)
second = build_self_build_readiness(project, system_version="0.14.1", baseline_commit_sha=BASELINE)
assert first["schema"] == "zoeos.self-build-readiness.v1"
assert first["fingerprint_sha256"] == second["fingerprint_sha256"]
assert first["ready_for_self_change_preflight"] is True
assert first["recommended_next_step"]["executable"] is False
assert first["authority"] == {
    "mode": "advisory_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}
assert first["handoff"] == "self_change_preflight"
assert set(first["control_snapshot"]["files"]) == {"CONTROL.json"}

(project / "CONTROL.json").unlink()
blocked = build_self_build_readiness(project, system_version="0.14.1", baseline_commit_sha=BASELINE)
assert blocked["ready_for_self_change_preflight"] is False
assert blocked["blockers"] == ["missing_control_file:CONTROL.json"]

try:
    build_self_build_readiness(project, system_version="0.14.1", baseline_commit_sha="main")
    raise AssertionError("malformed baseline SHA must fail")
except SelfBuildReadinessError as exc:
    assert str(exc) == "baseline_commit_sha_must_be_40_hex"

root = Path(__file__).resolve().parents[1]
policy = json.loads((root / "SELF_BUILD_READINESS_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((root / "SELF_BUILD_READINESS_MANIFEST.json").read_text(encoding="utf-8"))
assert policy["authority"]["execute_commands"] is False
assert policy["authority"]["merge"] is False
assert manifest["required_test"] == "tests/smoke_test_v0141_self_build_readiness.py"

system = json.loads((root / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert tuple(int(x) for x in system["version"].split(".")[:3]) >= (0, 14, 0)
assert system["cognitive_core"]["next_step_planner_component_version"] == "0.13.0"
assert system["cognitive_core"]["learning_planner_mode"] == "advisory_ranking_only"

print(json.dumps({
    "v0141_readiness_packet_deterministic": "pass",
    "v0141_hash_only_declared_control_snapshot": "pass",
    "v0141_advisory_next_step_only": "pass",
    "v0141_no_execution_merge_promotion_authority": "pass",
    "v0141_missing_control_fails_closed": "pass",
    "v0141_malformed_baseline_sha_rejected": "pass",
    "v0141_existing_v013_planner_contract_preserved": "pass",
    "v0140_or_later_system_contract_preserved": "pass"
}, indent=2))
