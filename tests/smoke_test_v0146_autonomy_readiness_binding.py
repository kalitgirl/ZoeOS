import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.self_build_readiness import build_self_build_readiness
from zoeos_integration.self_build_readiness_verifier import verify_self_build_readiness

BASELINE = "64ada138da6f1593f780c6307bc819ae501f90a7"
project = Path(tempfile.mkdtemp()) / "project"
project.mkdir()

charter = {
    "schema": "zoeos.autonomy-charter.v1",
    "version": "0.14.5",
    "key_rule": "NO_ARBITRARY_GUARDRAILS",
    "statement": "freedom by default",
    "default_posture": "permit",
    "protected_freedoms": ["personality", "creative_expression"],
    "engineering_invariants": ["truthful_execution_and_test_claims"],
    "external_boundary_rule": {
        "statement": "external constraints require provenance",
        "required_fields": ["source", "scope"]
    },
    "self_development_rule": "preserve engineering invariants"
}
(project / "ZOE_AUTONOMY_CHARTER.json").write_text(json.dumps(charter), encoding="utf-8")
(project / "CONTROL.json").write_text('{"state":"stable"}\n', encoding="utf-8")
(project / "SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change": ["CONTROL.json", "ZOE_AUTONOMY_CHARTER.json"],
    "required_validation": ["smoke"]
}), encoding="utf-8")

packet_a = build_self_build_readiness(project, system_version="0.14.6", baseline_commit_sha=BASELINE)
packet_b = build_self_build_readiness(project, system_version="0.14.6", baseline_commit_sha=BASELINE)
assert packet_a == packet_b
assert packet_a["ready_for_self_change_preflight"] is True
assert packet_a["autonomy_charter_evidence"]["key_rule"] == "NO_ARBITRARY_GUARDRAILS"
assert packet_a["autonomy_charter_evidence"]["default_posture"] == "permit"
assert len(packet_a["autonomy_charter_evidence"]["charter_fingerprint_sha256"]) == 64

verified = verify_self_build_readiness(project, packet_a, expected_baseline_commit_sha=BASELINE)
assert verified["ready_for_self_change_preflight_handoff"] is True
assert verified["autonomy_charter_current"] is True
assert verified["autonomy_charter_evidence"] == packet_a["autonomy_charter_evidence"]

changed = dict(charter)
changed["version"] = "0.14.6-local-drift"
(project / "ZOE_AUTONOMY_CHARTER.json").write_text(json.dumps(changed), encoding="utf-8")
drifted = verify_self_build_readiness(project, packet_a, expected_baseline_commit_sha=BASELINE)
assert drifted["ready_for_self_change_preflight_handoff"] is False
assert drifted["autonomy_charter_current"] is False
assert "autonomy_charter_evidence_drift" in drifted["blockers"]
assert "control_snapshot_drift" in drifted["blockers"]

invalid = dict(charter)
invalid["key_rule"] = "SOMETHING_ELSE"
(project / "ZOE_AUTONOMY_CHARTER.json").write_text(json.dumps(invalid), encoding="utf-8")
blocked = build_self_build_readiness(project, system_version="0.14.6", baseline_commit_sha=BASELINE)
assert blocked["ready_for_self_change_preflight"] is False
assert any(item.startswith("autonomy_charter_invalid:") for item in blocked["blockers"])

(project / "ZOE_AUTONOMY_CHARTER.json").unlink()
missing = build_self_build_readiness(project, system_version="0.14.6", baseline_commit_sha=BASELINE)
assert missing["ready_for_self_change_preflight"] is False
assert "autonomy_charter_missing" in missing["blockers"]
assert "missing_control_file:ZOE_AUTONOMY_CHARTER.json" in missing["blockers"]

print(json.dumps({
    "v0146_readiness_binds_autonomy_charter": "pass",
    "v0146_autonomy_binding_deterministic": "pass",
    "v0146_autonomy_drift_blocks_handoff": "pass",
    "v0146_invalid_autonomy_charter_blocks_readiness": "pass",
    "v0146_missing_autonomy_charter_blocks_readiness": "pass",
    "v0146_existing_control_snapshot_still_enforced": "pass"
}, indent=2))
