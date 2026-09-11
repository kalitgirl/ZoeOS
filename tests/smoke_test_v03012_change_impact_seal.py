import copy
import json
import tempfile
from pathlib import Path

from zoeos_integration.change_impact_seal import (
    build_change_impact_seal,
    verify_change_impact_seal,
)

ROOT = Path(__file__).resolve().parents[1]
FILES = ["zoeos_integration/change_impact_seal.py"]
TESTS = [
    "tests/smoke_test_v03011_change_impact.py",
    "tests/smoke_test_v03012_change_impact_seal.py",
]

seal_a = build_change_impact_seal(ROOT, touched_files=FILES, declared_tests=TESTS)
seal_b = build_change_impact_seal(ROOT, touched_files=FILES, declared_tests=list(reversed(TESTS)))
assert seal_a == seal_b
assert seal_a["valid_for_trusted_build_handoff"] is True
assert seal_a["change_impact_evidence"]["valid"] is True
assert len(seal_a["fingerprint_sha256"]) == 64

verification_a = verify_change_impact_seal(ROOT, seal_a, touched_files=FILES, declared_tests=TESTS)
verification_b = verify_change_impact_seal(ROOT, seal_a, touched_files=FILES, declared_tests=list(reversed(TESTS)))
assert verification_a == verification_b
assert verification_a["valid_for_trusted_build_handoff"] is True
assert verification_a["blockers"] == []

file_drift = verify_change_impact_seal(
    ROOT,
    seal_a,
    touched_files=["zoeos_integration/change_impact.py"],
    declared_tests=TESTS,
)
assert file_drift["valid_for_trusted_build_handoff"] is False
assert "touched_files_drift" in file_drift["blockers"]
assert "change_impact_evidence_drift" in file_drift["blockers"]

test_drift = verify_change_impact_seal(
    ROOT,
    seal_a,
    touched_files=FILES,
    declared_tests=["tests/smoke_test_v03011_change_impact.py"],
)
assert test_drift["valid_for_trusted_build_handoff"] is False
assert "declared_tests_drift" in test_drift["blockers"]
assert "current_change_impact_invalid" in test_drift["blockers"]

tampered = copy.deepcopy(seal_a)
tampered["touched_files"] = ["zoeos_integration/change_plan.py"]
tampered_result = verify_change_impact_seal(ROOT, tampered, touched_files=FILES, declared_tests=TESTS)
assert "seal_fingerprint_mismatch" in tampered_result["blockers"]

escalated = copy.deepcopy(seal_a)
escalated["authority"]["may_edit_files"] = True
escalated_result = verify_change_impact_seal(ROOT, escalated, touched_files=FILES, declared_tests=TESTS)
assert "seal_authority_escalation" in escalated_result["blockers"]

fixture = Path(tempfile.mkdtemp())
fixture_policy = json.loads((ROOT / "CHANGE_IMPACT_POLICY.json").read_text(encoding="utf-8"))
(fixture / "CHANGE_IMPACT_POLICY.json").write_text(json.dumps(fixture_policy), encoding="utf-8")
fixture_seal = build_change_impact_seal(fixture, touched_files=FILES, declared_tests=TESTS)
fixture_policy["version"] = "1.0.1"
(fixture / "CHANGE_IMPACT_POLICY.json").write_text(json.dumps(fixture_policy), encoding="utf-8")
policy_drift = verify_change_impact_seal(fixture, fixture_seal, touched_files=FILES, declared_tests=TESTS)
assert policy_drift["valid_for_trusted_build_handoff"] is False
assert "change_impact_policy_version_drift" in policy_drift["blockers"]
assert "change_impact_policy_fingerprint_drift" in policy_drift["blockers"]

for evidence in (seal_a, verification_a):
    authority = evidence["authority"]
    assert authority["may_execute_commands"] is False
    assert authority["may_edit_files"] is False
    assert authority["may_stage_or_push"] is False
    assert authority["may_merge"] is False
    assert authority["may_promote"] is False

print(json.dumps({
    "v03012_change_impact_seal_deterministic": "pass",
    "v03012_exact_impact_seal_accepts": "pass",
    "v03012_touched_file_drift_blocks_handoff": "pass",
    "v03012_declared_test_drift_blocks_handoff": "pass",
    "v03012_invalid_current_coverage_blocks_handoff": "pass",
    "v03012_policy_drift_blocks_handoff": "pass",
    "v03012_tampered_seal_rejected": "pass",
    "v03012_authority_escalation_rejected": "pass",
    "v03012_change_impact_seal_has_no_execution_authority": "pass"
}, indent=2))
