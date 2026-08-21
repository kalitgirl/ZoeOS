import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.validation_outcome_learning_hook import ValidationOutcomeLearningHook, ValidationOutcomeLearningHookError


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def decision():
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.10",
        "record_kind": "zoeos_context_bound_proposal_validation_decision",
        "source_proposal_context_fingerprint": "1" * 64,
        "source_context_bound_ranking_fingerprint": "2" * 64,
        "candidate_id": "small",
        "head_sha": "a" * 40,
        "current_branch": "agent/evolution",
        "adaptive_risk": 0.2,
        "confidence": 0.9,
        "reversibility": 1.0,
        "testability": 1.0,
        "required_tests": ["smoke", "integrity"],
        "rollback_plan": "remove additive files",
        "context_binding_verified": True,
        "head_and_branch_freshness_verified": True,
        "protected_invariants_verified": True,
        "tests_verified_present": True,
        "rollback_verified_present": True,
        "execution_preparation_permitted_next": True,
        "validation_only": True,
        "execution_authorized": False,
        "code_modified": False,
        "repository_action_performed": False,
        "network_action_performed": False,
        "project_command_executed": False,
    }
    value["context_bound_validation_fingerprint"] = hashlib.sha256(canonical(value)).hexdigest()
    return value


def outcome(status="success"):
    return {
        "status": status,
        "executed_tests": ["smoke", "integrity"],
        "test_evidence_fingerprint": "e" * 64,
        "reusable_lessons": ["keep exact-set test binding"],
        "failure_reasons": [] if status == "success" else ["integrity mismatch"],
    }

hook = ValidationOutcomeLearningHook()
base = decision()
record = hook.record(base, outcome(), component_version="1.21.5.5.19.55.12.11")
assert hook.verify(record).ok
assert hook.record(base, outcome(), component_version="1.21.5.5.19.55.12.11")["validation_outcome_learning_fingerprint"] == record["validation_outcome_learning_fingerprint"]
assert record["success_count_delta"] == 1 and record["failure_count_delta"] == 0

failure = hook.record(base, outcome("failure"), component_version="1.21.5.5.19.55.12.11")
assert hook.verify(failure).ok
assert failure["failure_count_delta"] == 1 and failure["success_count_delta"] == 0

bad_tests = outcome(); bad_tests["executed_tests"] = ["smoke"]
try:
    hook.record(base, bad_tests, component_version="1.21.5.5.19.55.12.11")
    raise AssertionError
except ValidationOutcomeLearningHookError as exc:
    assert "executed_tests_must_match_required_tests" in str(exc)

bad_decision = dict(base); bad_decision["candidate_id"] = "tampered"
try:
    hook.record(bad_decision, outcome(), component_version="1.21.5.5.19.55.12.11")
    raise AssertionError
except ValidationOutcomeLearningHookError as exc:
    assert "validation_decision_not_verified" in str(exc)

bad_evidence = outcome(); bad_evidence["test_evidence_fingerprint"] = "short"
try:
    hook.record(base, bad_evidence, component_version="1.21.5.5.19.55.12.11")
    raise AssertionError
except ValidationOutcomeLearningHookError as exc:
    assert "test_evidence_fingerprint_required" in str(exc)

bad_failure = outcome("failure"); bad_failure["failure_reasons"] = []
try:
    hook.record(base, bad_failure, component_version="1.21.5.5.19.55.12.11")
    raise AssertionError
except ValidationOutcomeLearningHookError as exc:
    assert "failure_reasons_required" in str(exc)

tampered = dict(record); tampered["status"] = "failure"
assert "validation_outcome_learning_fingerprint_mismatch" in hook.verify(tampered).reasons

print(json.dumps({
    "verified_success_record": "pass",
    "deterministic_record": "pass",
    "failure_record_supported": "pass",
    "exact_required_test_set_enforced": "pass",
    "tampered_validation_decision_rejected": "pass",
    "test_evidence_fingerprint_required": "pass",
    "failure_reason_required": "pass",
    "learning_record_tamper_detected": "pass"
}, indent=2))
