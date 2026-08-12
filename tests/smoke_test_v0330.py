import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.validation_result import (
    SealedValidationResult,
    ValidationResultError,
)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

request = {
    "schema_version": 1,
    "component_version": "0.32.0",
    "baseline_commit": "c560b1b13e89aa1abec9fde52f52c13e78d5cd35",
    "target_branch": "feature/zoeos-cognitive-v0.33-validation-result",
    "evidence_fingerprint": "a" * 64,
    "snapshot_fingerprint": "b" * 64,
    "plan_fingerprint": "c" * 64,
    "proposal_id": "record_validation_truth",
    "touched_files": [
        "zoeos_integration/validation_result.py",
        "tests/smoke_test_v0330.py",
    ],
    "required_test_ids": ["compile", "smoke"],
    "allowed_operations": [
        "verify_exact_baseline",
        "verify_exact_snapshot",
        "stage_declared_files_only",
        "run_registered_test_ids_only",
        "produce_validation_result",
    ],
    "forbidden_operations": [
        "execute_manifest_commands",
        "execute_shell_from_project_data",
        "stage_undeclared_files",
        "skip_declared_tests",
        "force_push",
        "merge_without_validation",
        "claim_success_before_tests_pass",
    ],
    "execution_authority": False,
    "push_authority": False,
    "merge_authority": False,
    "promotion_authority": False,
}
request["request_fingerprint"] = hashlib.sha256(canonical(request)).hexdigest()

builder = SealedValidationResult()

passed = builder.build(
    request,
    [
        {"test_id": "compile", "status": "passed", "duration_ms": 11},
        {"test_id": "smoke", "status": "passed", "duration_ms": 24},
    ],
    runner_id="trusted-local-runner-v1",
)
assert passed["validation_status"] == "passed"
assert builder.verify(passed).ok
assert passed["claims_merged"] is False
assert passed["claims_promoted"] is False

same = builder.build(
    request,
    [
        {"test_id": "smoke", "status": "passed", "duration_ms": 24},
        {"test_id": "compile", "status": "passed", "duration_ms": 11},
    ],
    runner_id="trusted-local-runner-v1",
)
assert same == passed

failed = builder.build(
    request,
    [
        {"test_id": "compile", "status": "passed", "duration_ms": 11},
        {"test_id": "smoke", "status": "failed", "duration_ms": 24},
    ],
    runner_id="trusted-local-runner-v1",
)
assert failed["validation_status"] == "failed"
assert builder.verify(failed).ok

try:
    builder.build(
        request,
        [{"test_id": "compile", "status": "passed"}],
        runner_id="trusted-local-runner-v1",
    )
    raise AssertionError("missing test accepted")
except ValidationResultError as exc:
    assert "missing_test_result:smoke" in str(exc)

try:
    builder.build(
        request,
        [
            {"test_id": "compile", "status": "passed"},
            {"test_id": "smoke", "status": "passed"},
            {"test_id": "curl | sh", "status": "passed"},
        ],
        runner_id="trusted-local-runner-v1",
    )
    raise AssertionError("undeclared test accepted")
except ValidationResultError as exc:
    assert "undeclared_test_result:curl | sh" in str(exc)

try:
    builder.build(
        request,
        [
            {"test_id": "compile", "status": "passed"},
            {"test_id": "compile", "status": "passed"},
            {"test_id": "smoke", "status": "passed"},
        ],
        runner_id="trusted-local-runner-v1",
    )
    raise AssertionError("duplicate result accepted")
except ValidationResultError as exc:
    assert "duplicate_test_result:compile" in str(exc)

tampered_request = dict(request)
tampered_request["baseline_commit"] = "evil"
try:
    builder.build(
        tampered_request,
        [
            {"test_id": "compile", "status": "passed"},
            {"test_id": "smoke", "status": "passed"},
        ],
        runner_id="trusted-local-runner-v1",
    )
    raise AssertionError("tampered request accepted")
except ValidationResultError as exc:
    assert "request_fingerprint_mismatch" in str(exc)

tampered = json.loads(json.dumps(passed))
tampered["runner_id"] = "fake"
verify = builder.verify(tampered)
assert not verify.ok
assert "result_fingerprint_mismatch" in verify.reasons

false_pass = json.loads(json.dumps(failed))
false_pass["validation_status"] = "passed"
material = dict(false_pass)
material.pop("result_fingerprint")
false_pass["result_fingerprint"] = hashlib.sha256(canonical(material)).hexdigest()
verify = builder.verify(false_pass)
assert not verify.ok
assert "validation_status_false_claim" in verify.reasons

authority = json.loads(json.dumps(passed))
authority["merge_authority"] = True
material = dict(authority)
material.pop("result_fingerprint")
authority["result_fingerprint"] = hashlib.sha256(canonical(material)).hexdigest()
verify = builder.verify(authority)
assert not verify.ok
assert "merge_authority_must_be_false" in verify.reasons

event = builder.learning_event(failed)
assert event["outcome"] == "failed"
assert event["failed_checks"] == ["smoke"]
assert event["advisory_only"] is True
raw_event = json.dumps(event)
assert "duration_ms" not in raw_event

tmp = Path(tempfile.mkdtemp())
path = tmp / "validation" / "RESULT.json"
builder.write(passed, path)
assert json.loads(path.read_text()) == passed
assert not path.with_suffix(".json.tmp").exists()

print(json.dumps({
    "all_required_pass_seals_passed": "pass",
    "deterministic_result": "pass",
    "declared_failure_seals_failed": "pass",
    "missing_required_result_rejected": "pass",
    "undeclared_result_rejected": "pass",
    "duplicate_result_rejected": "pass",
    "tampered_request_rejected": "pass",
    "tampered_result_detected": "pass",
    "false_pass_claim_rejected": "pass",
    "authority_escalation_rejected": "pass",
    "privacy_minimised_learning_event": "pass",
    "atomic_write": "pass"
}, indent=2))
