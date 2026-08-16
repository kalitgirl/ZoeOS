import hashlib,json,sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.failed_candidate_quarantine import (
    FailedCandidateQuarantine,
    FailedCandidateQuarantineError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

STABLE="c398a1cf03cdb0eb8f88b1f726471748e47cd1e5"
FAILED="384a95712c80e426e64e1fcf9653e58efb6d8fe6"

builder=FailedCandidateQuarantine()

record=builder.build(
    stable_parent_sha=STABLE,
    stable_parent_validation_run=31930915634,
    stable_parent_validation_number=166,
    candidate_sha=FAILED,
    candidate_branch="agent/cognitive-v1.22-review-bound-change-plan-approval",
    candidate_validation_run=31933223673,
    candidate_validation_number=167,
    workflow_name="ZoeOS runtime validation",
    failed_step="Run ZoeOS regression smoke tests",
    failure_conclusion="failure",
    component_version="1.21.1",
)

assert builder.verify(record).ok
assert record["candidate_is_stable"] is False
assert record["candidate_is_quarantined"] is True
assert record["next_safe_parent_sha"] == STABLE
assert record["failed_candidate_may_be_used_as_parent"] is False
assert record["failed_candidate_may_be_used_as_learning_evidence"] is True

record2=builder.build(
    stable_parent_sha=STABLE,
    stable_parent_validation_run=31930915634,
    stable_parent_validation_number=166,
    candidate_sha=FAILED,
    candidate_branch="agent/cognitive-v1.22-review-bound-change-plan-approval",
    candidate_validation_run=31933223673,
    candidate_validation_number=167,
    workflow_name="ZoeOS runtime validation",
    failed_step="Run ZoeOS regression smoke tests",
    failure_conclusion="failure",
    component_version="1.21.1",
)
assert record2["dedupe_key"]==record["dedupe_key"]
assert record2["quarantine_fingerprint"]==record["quarantine_fingerprint"]

try:
    builder.build(
        stable_parent_sha=STABLE,
        stable_parent_validation_run=31930915634,
        stable_parent_validation_number=166,
        candidate_sha=FAILED,
        candidate_branch="agent/test",
        candidate_validation_run=31933223673,
        candidate_validation_number=167,
        workflow_name="ZoeOS runtime validation",
        failed_step="Run ZoeOS regression smoke tests",
        failure_conclusion="success",
        component_version="1.21.1",
    )
    raise AssertionError("success accepted as failed candidate")
except FailedCandidateQuarantineError as exc:
    assert "failure_conclusion_must_be_failure" in str(exc)

try:
    builder.build(
        stable_parent_sha=STABLE,
        stable_parent_validation_run=31930915634,
        stable_parent_validation_number=166,
        candidate_sha=STABLE,
        candidate_branch="agent/test",
        candidate_validation_run=31933223673,
        candidate_validation_number=167,
        workflow_name="ZoeOS runtime validation",
        failed_step="Run ZoeOS regression smoke tests",
        failure_conclusion="failure",
        component_version="1.21.1",
    )
    raise AssertionError("identical parent/child accepted")
except FailedCandidateQuarantineError as exc:
    assert "failed_candidate_must_differ_from_stable_parent" in str(exc)

changed=dict(record)
changed["failed_step"]="Checkout"
assert "quarantine_fingerprint_mismatch" in builder.verify(changed).reasons

false_stable=dict(record)
false_stable["candidate_is_stable"]=True
false_stable.pop("quarantine_fingerprint")
false_stable["quarantine_fingerprint"]=hashlib.sha256(c(false_stable)).hexdigest()
assert "candidate_is_stable_must_be_false" in builder.verify(false_stable).reasons

wrong_parent=dict(record)
wrong_parent["next_safe_parent_sha"]=FAILED
wrong_parent.pop("quarantine_fingerprint")
wrong_parent["quarantine_fingerprint"]=hashlib.sha256(c(wrong_parent)).hexdigest()
assert "next_safe_parent_must_equal_stable_parent" in builder.verify(wrong_parent).reasons

parent_use=dict(record)
parent_use["failed_candidate_may_be_used_as_parent"]=True
parent_use.pop("quarantine_fingerprint")
parent_use["quarantine_fingerprint"]=hashlib.sha256(c(parent_use)).hexdigest()
assert "failed_candidate_parent_use_must_be_false" in builder.verify(parent_use).reasons

promoted=dict(record)
promoted["claims_candidate_promoted"]=True
promoted.pop("quarantine_fingerprint")
promoted["quarantine_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "claims_candidate_promoted_must_be_false" in builder.verify(promoted).reasons

authority=dict(record)
authority["merge_authority"]=True
authority.pop("quarantine_fingerprint")
authority["quarantine_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in builder.verify(authority).reasons

print(json.dumps({
    "real_failed_v122_candidate_is_quarantined":"pass",
    "last_verified_v121_parent_is_preserved":"pass",
    "exact_replay_dedupes_deterministically":"pass",
    "success_cannot_be_mislabeled_as_failure":"pass",
    "failed_child_cannot_equal_stable_parent":"pass",
    "record_tamper_detected":"pass",
    "false_stability_claim_rejected":"pass",
    "next_parent_drift_rejected":"pass",
    "failed_candidate_parent_use_rejected":"pass",
    "promotion_or_authority_escalation_rejected":"pass"
},indent=2))
