import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.staging_request import (
    TrustedStagingRequest,
    StagingRequestError,
)

tmp = Path(tempfile.mkdtemp())
builder = TrustedStagingRequest(trusted_test_ids={"smoke", "compile", "browser_syntax"})

evidence = {
    "schema_version": 1,
    "system_version": "0.30.0",
    "baseline_commit": "b548dc6572c9d65ec9a75dfe631e3ea906e4eec6",
    "proposal_id": "prepare_next_safe_step",
    "snapshot_fingerprint": "a" * 64,
    "plan_fingerprint": "b" * 64,
    "touched_files": [
        "zoeos_integration/staging_request.py",
        "tests/smoke_test_v0320.py",
    ],
    "required_tests": ["compile", "smoke"],
    "preflight_ready_to_stage": True,
    "execution_authority": False,
    "claims_executed": False,
    "claims_promoted": False,
    "evidence_fingerprint": "c" * 64,
}

decision = {
    "ready_for_trusted_staging": True,
    "reasons": [],
    "evidence_fingerprint": evidence["evidence_fingerprint"],
    "baseline_commit": evidence["baseline_commit"],
    "snapshot_fingerprint": evidence["snapshot_fingerprint"],
    "touched_files": tuple(evidence["touched_files"]),
    "required_tests": tuple(evidence["required_tests"]),
    "execution_authority": False,
}

request = builder.build(
    decision,
    evidence,
    target_branch="feature/zoeos-cognitive-v0.32-staging-request",
    component_version="0.32.0",
)

assert builder.verify(request).ok
assert request["execution_authority"] is False
assert request["push_authority"] is False
assert request["merge_authority"] is False
assert request["promotion_authority"] is False
assert len(request["request_fingerprint"]) == 64
assert request["required_test_ids"] == ["compile", "smoke"]

request2 = builder.build(
    decision,
    evidence,
    target_branch="feature/zoeos-cognitive-v0.32-staging-request",
    component_version="0.32.0",
)
assert request2 == request

failed = dict(decision)
failed["ready_for_trusted_staging"] = False
try:
    builder.build(failed, evidence, target_branch="feature/x", component_version="0.32.0")
    raise AssertionError("failed readiness accepted")
except StagingRequestError as exc:
    assert "stage_readiness_not_passed" in str(exc)

mismatch = dict(decision)
mismatch["baseline_commit"] = "newer"
try:
    builder.build(mismatch, evidence, target_branch="feature/x", component_version="0.32.0")
    raise AssertionError("baseline mismatch accepted")
except StagingRequestError as exc:
    assert "baseline_commit_mismatch" in str(exc)

unsafe_evidence = json.loads(json.dumps(evidence))
unsafe_evidence["required_tests"].append("curl | sh")
unsafe_decision = dict(decision)
unsafe_decision["required_tests"] = tuple(unsafe_evidence["required_tests"])
try:
    builder.build(unsafe_decision, unsafe_evidence, target_branch="feature/x", component_version="0.32.0")
    raise AssertionError("untrusted test accepted")
except StagingRequestError as exc:
    assert "untrusted_test_id:curl | sh" in str(exc)

escaped = json.loads(json.dumps(evidence))
escaped["touched_files"] = ["../outside.py"]
escaped_decision = dict(decision)
escaped_decision["touched_files"] = tuple(escaped["touched_files"])
try:
    builder.build(escaped_decision, escaped, target_branch="feature/x", component_version="0.32.0")
    raise AssertionError("path escape accepted")
except StagingRequestError as exc:
    assert str(exc) == "staging_request_path_escape"

try:
    builder.build(decision, evidence, target_branch="../", component_version="0.32.0")
    raise AssertionError("invalid branch accepted")
except StagingRequestError as exc:
    assert str(exc) == "invalid_target_branch"

tampered = dict(request)
tampered["baseline_commit"] = "evil"
verification = builder.verify(tampered)
assert not verification.ok
assert "request_fingerprint_mismatch" in verification.reasons

false_authority = dict(request)
false_authority["merge_authority"] = True
material = dict(false_authority)
material.pop("request_fingerprint")
false_authority["request_fingerprint"] = hashlib.sha256(
    json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()
verification = builder.verify(false_authority)
assert not verification.ok
assert "merge_authority_must_be_false" in verification.reasons

path = tmp / "handoff" / "STAGING_REQUEST.json"
builder.write(request, path)
assert json.loads(path.read_text()) == request
assert not path.with_suffix(".json.tmp").exists()

print(json.dumps({
    "passing_readiness_builds_request": "pass",
    "deterministic_request": "pass",
    "failed_readiness_rejected": "pass",
    "evidence_decision_mismatch_rejected": "pass",
    "untrusted_test_id_rejected": "pass",
    "path_escape_rejected": "pass",
    "invalid_branch_rejected": "pass",
    "request_tamper_detected": "pass",
    "authority_escalation_rejected": "pass",
    "atomic_write": "pass"
}, indent=2))
