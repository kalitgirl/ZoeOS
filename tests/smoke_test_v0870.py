import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.distinct_recurrence_validation_result import (
    DistinctRecurrenceValidationResultRecorder,
    DistinctRecurrenceValidationResultError,
)

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

request={
    "schema_version":1,
    "component_version":"0.86.0",
    "baseline_commit":"f5914fd4a402d9056d7ad8a8c171aebda2a76fcf",
    "target_branch":"agent/cognitive-v0.86-distinct-recurrence-staging-request",
    "evidence_fingerprint":"a"*64,
    "distinct_recurrence_provenance_bound":True,
    "distinct_recurrence_provenance_fingerprint":"b"*64,
    "dedupe_contract":"outcome_fingerprint",
    "minimum_distinct_outcomes":2,
    "distinct_outcome_count":2,
    "source_outcome_fingerprints":["1"*64,"2"*64],
    "source_learning_record_hashes":["3"*64,"4"*64],
    "learning_ledger_tip_hash":"5"*64,
    "original_learned_proposal_id":"learned-1",
    "learned_recipe_fingerprint":"6"*64,
    "learned_failure_key":"promotion_release_not_observed",
    "sealed_recipe_proposal_id":"sealed-1",
    "sealed_recipe_fingerprint":"7"*64,
    "snapshot_fingerprint":"8"*64,
    "plan_fingerprint":"9"*64,
    "touched_files":["tests/x.py","zoeos_integration/x.py"],
    "required_test_ids":["compile","smoke"],
    "distinct_recurrence_stage_readiness_checked":True,
    "execution_authority":False,"staging_authority":False,
    "push_authority":False,"merge_authority":False,"promotion_authority":False,
    "claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,
}
request["request_fingerprint"]=hashlib.sha256(c(request)).hexdigest()

rec=DistinctRecurrenceValidationResultRecorder()
passed=rec.build(
    request,
    runner_id="trusted-runner",
    test_results=[
        {"test_id":"compile","status":"passed"},
        {"test_id":"smoke","status":"passed"},
    ],
    component_version="0.87.0",
)
assert rec.verify(passed).ok
assert passed["validation_status"]=="passed"
assert passed["source_outcome_fingerprints"]==["1"*64,"2"*64]
assert passed["distinct_recurrence_provenance_fingerprint"]=="b"*64

failed=rec.build(
    request,
    runner_id="trusted-runner",
    test_results=[
        {"test_id":"compile","status":"passed"},
        {"test_id":"smoke","status":"failed"},
    ],
    component_version="0.87.0",
)
assert rec.verify(failed).ok
assert failed["validation_status"]=="failed"

missing=[{"test_id":"compile","status":"passed"}]
try:
    rec.build(request,runner_id="trusted-runner",test_results=missing,component_version="0.87.0")
    raise AssertionError("missing result accepted")
except DistinctRecurrenceValidationResultError as exc:
    assert "missing_test_result:smoke" in str(exc)

tam=dict(request)
tam["source_outcome_fingerprints"]=["1"*64,"1"*64]
tam.pop("request_fingerprint")
tam["request_fingerprint"]=hashlib.sha256(c(tam)).hexdigest()
try:
    rec.build(tam,runner_id="trusted-runner",test_results=[
        {"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"}],component_version="0.87.0")
    raise AssertionError("replay accepted")
except DistinctRecurrenceValidationResultError as exc:
    assert "duplicate_source_outcome_fingerprint" in str(exc)

changed=dict(passed)
changed["validation_status"]="failed"
assert "result_fingerprint_mismatch" in rec.verify(changed).reasons

false=dict(failed)
false["validation_status"]="passed"
false.pop("result_fingerprint")
false["result_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "validation_status_false_claim" in rec.verify(false).reasons

auth=dict(passed)
auth["merge_authority"]=True
auth.pop("result_fingerprint")
auth["result_fingerprint"]=hashlib.sha256(c(auth)).hexdigest()
assert "merge_authority_must_be_false" in rec.verify(auth).reasons

print(json.dumps({
    "passing_results_record_pass":"pass",
    "failing_results_record_fail":"pass",
    "distinct_recurrence_lineage_preserved":"pass",
    "missing_test_rejected":"pass",
    "replayed_source_outcomes_rejected":"pass",
    "result_tamper_detected":"pass",
    "false_validation_claim_rejected":"pass",
    "authority_escalation_rejected":"pass"
},indent=2))
