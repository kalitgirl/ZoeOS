import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.self_build_handoff_seal import (
    SelfBuildHandoffSealError,
    seal_self_build_handoff,
)
from zoeos_integration.self_build_readiness import build_self_build_readiness
from zoeos_integration.self_build_readiness_verifier import verify_self_build_readiness

BASELINE = "0ebb3bc5c76773cbe73dcc6a55c6a65218ffffc6"
project = Path(tempfile.mkdtemp()) / "project"
project.mkdir()
(project / "SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change": ["CONTROL.json"],
    "required_validation": ["smoke"]
}), encoding="utf-8")
(project / "CONTROL.json").write_text('{"state":"stable"}\n', encoding="utf-8")

packet = build_self_build_readiness(project, system_version="0.14.3", baseline_commit_sha=BASELINE)
verification = verify_self_build_readiness(project, packet, expected_baseline_commit_sha=BASELINE)
first = seal_self_build_handoff(packet, verification, expected_baseline_commit_sha=BASELINE)
second = seal_self_build_handoff(packet, verification, expected_baseline_commit_sha=BASELINE)
assert first["schema"] == "zoeos.self-build-handoff-seal.v1"
assert first["ready_for_self_change_preflight"] is True
assert first["blockers"] == []
assert first["sealed_for"] == "self_change_preflight"
assert first["readiness_fingerprint_sha256"] == packet["fingerprint_sha256"]
assert first["verification_fingerprint_sha256"] == verification["fingerprint_sha256"]
assert first["fingerprint_sha256"] == second["fingerprint_sha256"]
assert first["authority"]["may_execute_commands"] is False
assert first["authority"]["may_edit_files"] is False
assert first["authority"]["may_stage_or_push"] is False
assert first["authority"]["may_merge"] is False
assert first["authority"]["may_promote"] is False

other_packet = build_self_build_readiness(project, system_version="0.14.3-other", baseline_commit_sha=BASELINE)
mismatched = seal_self_build_handoff(other_packet, verification, expected_baseline_commit_sha=BASELINE)
assert mismatched["ready_for_self_change_preflight"] is False
assert "verification_not_bound_to_readiness_packet" in mismatched["blockers"]

(project / "CONTROL.json").write_text('{"state":"drifted"}\n', encoding="utf-8")
blocked_verification = verify_self_build_readiness(project, packet, expected_baseline_commit_sha=BASELINE)
(project / "CONTROL.json").write_text('{"state":"stable"}\n', encoding="utf-8")
blocked = seal_self_build_handoff(packet, blocked_verification, expected_baseline_commit_sha=BASELINE)
assert blocked["ready_for_self_change_preflight"] is False
assert "verification_not_ready" in blocked["blockers"]
assert "verification_has_blockers" in blocked["blockers"]

unsafe = dict(packet)
unsafe["authority"] = dict(packet["authority"])
unsafe["authority"]["may_edit_files"] = True
material = dict(unsafe)
material.pop("fingerprint_sha256", None)
unsafe["fingerprint_sha256"] = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
unsafe_seal = seal_self_build_handoff(unsafe, verification, expected_baseline_commit_sha=BASELINE)
assert unsafe_seal["ready_for_self_change_preflight"] is False
assert "readiness_authority_escalation" in unsafe_seal["blockers"]
assert "verification_not_bound_to_readiness_packet" in unsafe_seal["blockers"]

tampered = dict(packet)
tampered["system_version"] = "tampered"
try:
    seal_self_build_handoff(tampered, verification, expected_baseline_commit_sha=BASELINE)
    raise AssertionError("tampered packet must fail integrity verification")
except SelfBuildHandoffSealError as exc:
    assert str(exc) == "readiness_fingerprint_mismatch"

try:
    seal_self_build_handoff(packet, verification, expected_baseline_commit_sha="main")
    raise AssertionError("malformed expected baseline must fail")
except SelfBuildHandoffSealError as exc:
    assert str(exc) == "expected_baseline_commit_sha_must_be_40_hex"

print(json.dumps({
    "v0143_handoff_seal_deterministic": "pass",
    "v0143_exact_readiness_verification_binding": "pass",
    "v0143_mismatched_verification_blocks_handoff": "pass",
    "v0143_failed_verification_blocks_handoff": "pass",
    "v0143_authority_escalation_blocks_handoff": "pass",
    "v0143_tampered_readiness_rejected": "pass",
    "v0143_malformed_baseline_rejected": "pass",
    "v0143_seal_has_no_execution_authority": "pass"
}, indent=2))
