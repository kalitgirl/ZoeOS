import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.self_build_readiness import build_self_build_readiness
from zoeos_integration.self_build_readiness_verifier import (
    SelfBuildReadinessVerificationError,
    verify_self_build_readiness,
)

BASELINE = "148883785fd40889db1e210665355754644a4740"
project = Path(tempfile.mkdtemp()) / "project"
project.mkdir()
(project / "SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change": ["CONTROL.json"],
    "required_validation": ["smoke"]
}), encoding="utf-8")
(project / "CONTROL.json").write_text('{"state":"stable"}\n', encoding="utf-8")

packet = build_self_build_readiness(project, system_version="0.14.2", baseline_commit_sha=BASELINE)
first = verify_self_build_readiness(project, packet, expected_baseline_commit_sha=BASELINE)
second = verify_self_build_readiness(project, packet, expected_baseline_commit_sha=BASELINE)
assert first["schema"] == "zoeos.self-build-readiness-verification.v1"
assert first["ready_for_self_change_preflight_handoff"] is True
assert first["control_snapshot_current"] is True
assert first["packet_integrity_ok"] is True
assert first["fingerprint_sha256"] == second["fingerprint_sha256"]
assert first["handoff"] == "self_change_preflight"
assert first["blockers"] == []

(project / "CONTROL.json").write_text('{"state":"changed"}\n', encoding="utf-8")
drifted = verify_self_build_readiness(project, packet, expected_baseline_commit_sha=BASELINE)
assert drifted["ready_for_self_change_preflight_handoff"] is False
assert drifted["control_snapshot_current"] is False
assert drifted["drift"]["changed"] == ["CONTROL.json"]
assert "control_snapshot_drift" in drifted["blockers"]
assert drifted["handoff"] is None

(project / "CONTROL.json").write_text('{"state":"stable"}\n', encoding="utf-8")
tampered = dict(packet)
tampered["recommended_next_step"] = dict(tampered["recommended_next_step"])
tampered["recommended_next_step"]["executable"] = True
tampered_result = verify_self_build_readiness(project, tampered, expected_baseline_commit_sha=BASELINE)
assert tampered_result["ready_for_self_change_preflight_handoff"] is False
assert "readiness_packet_fingerprint_mismatch" in tampered_result["blockers"]

wrong_baseline = verify_self_build_readiness(
    project,
    packet,
    expected_baseline_commit_sha="0" * 40,
)
assert wrong_baseline["ready_for_self_change_preflight_handoff"] is False
assert "baseline_commit_sha_mismatch" in wrong_baseline["blockers"]

unsafe = dict(packet)
unsafe["authority"] = dict(packet["authority"])
unsafe["authority"]["may_edit_files"] = True
unsafe_result = verify_self_build_readiness(project, unsafe, expected_baseline_commit_sha=BASELINE)
assert "readiness_authority_escalation" in unsafe_result["blockers"]
assert unsafe_result["ready_for_self_change_preflight_handoff"] is False

try:
    verify_self_build_readiness(project, packet, expected_baseline_commit_sha="main")
    raise AssertionError("malformed expected baseline must fail")
except SelfBuildReadinessVerificationError as exc:
    assert str(exc) == "expected_baseline_commit_sha_must_be_40_hex"

print(json.dumps({
    "v0142_readiness_revalidation_deterministic": "pass",
    "v0142_unchanged_controls_allow_handoff": "pass",
    "v0142_control_drift_blocks_handoff": "pass",
    "v0142_packet_tamper_blocks_handoff": "pass",
    "v0142_baseline_mismatch_blocks_handoff": "pass",
    "v0142_authority_escalation_blocks_handoff": "pass",
    "v0142_malformed_baseline_rejected": "pass"
}, indent=2))
