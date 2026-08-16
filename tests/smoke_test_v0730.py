import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_validation_result import OutcomeValidationResultRecorder,OutcomeValidationResultError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
request={
 'schema_version':1,'component_version':'0.72.0','baseline_commit':'a544009b0ccd5871fedd73b8e90cc2f890dc12cd',
 'target_branch':'agent/cognitive-v0.73-outcome-validation-result','evidence_fingerprint':'a'*64,
 'snapshot_fingerprint':'b'*64,'plan_fingerprint':'c'*64,'proposal_id':'sealed-1',
 'touched_files':['tests/x.py','zoeos_integration/x.py'],'required_test_ids':['compile','smoke'],
 'execution_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,
 'outcome_preflight_provenance_bound':True,'outcome_preflight_provenance_fingerprint':'d'*64,
 'original_learned_proposal_id':'learned-1','learned_recipe_fingerprint':'e'*64,
 'learned_failure_key':'promotion_release_not_observed','catalog_fingerprint':'f'*64,
 'sealed_recipe_fingerprint':'1'*64,'outcome_stage_readiness_checked':True,
}
request['request_fingerprint']=hashlib.sha256(c(request)).hexdigest()
rec=OutcomeValidationResultRecorder()
passed=rec.build(request,[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'passed'}],runner_id='trusted-runner-v1',component_version='0.73.0')
assert rec.verify(passed).ok and passed['validation_status']=='passed'
assert passed['outcome_preflight_provenance_fingerprint']=='d'*64
failed=rec.build(request,[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'failed'}],runner_id='trusted-runner-v1',component_version='0.73.0')
assert rec.verify(failed).ok and failed['validation_status']=='failed'
assert failed['outcome_preflight_provenance_fingerprint']=='d'*64
try: rec.build(request,[{'test_id':'compile','status':'passed'}],runner_id='x',component_version='0.73.0'); raise AssertionError
except OutcomeValidationResultError as exc: assert 'missing_test_result:smoke' in str(exc)
try: rec.build(request,[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'passed'},{'test_id':'extra','status':'passed'}],runner_id='x',component_version='0.73.0'); raise AssertionError
except OutcomeValidationResultError as exc: assert 'undeclared_test_result:extra' in str(exc)
tam=dict(request); tam['learned_failure_key']='evil'
try: rec.build(tam,[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'passed'}],runner_id='x',component_version='0.73.0'); raise AssertionError
except OutcomeValidationResultError as exc: assert 'request_fingerprint_mismatch' in str(exc)
missing=dict(request); missing['outcome_preflight_provenance_fingerprint']=None; missing.pop('request_fingerprint'); missing['request_fingerprint']=hashlib.sha256(c(missing)).hexdigest()
try: rec.build(missing,[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'passed'}],runner_id='x',component_version='0.73.0'); raise AssertionError
except OutcomeValidationResultError as exc: assert 'outcome_preflight_provenance_fingerprint_required' in str(exc)
changed=dict(passed); changed['learned_recipe_fingerprint']='0'*64
assert 'result_fingerprint_mismatch' in rec.verify(changed).reasons
false=dict(failed); false['validation_status']='passed'; false.pop('result_fingerprint'); false['result_fingerprint']=hashlib.sha256(c(false)).hexdigest()
assert 'validation_status_false_claim' in rec.verify(false).reasons
auth=dict(passed); auth['claims_promoted']=True; auth.pop('result_fingerprint'); auth['result_fingerprint']=hashlib.sha256(c(auth)).hexdigest()
assert 'claims_promoted_must_be_false' in rec.verify(auth).reasons
event=rec.learning_event(failed)
assert event['outcome']=='failed' and event['failed_checks']==['smoke']
assert event['outcome_preflight_provenance_fingerprint']=='d'*64
raw=json.dumps(event); assert 'runner_id' not in raw and 'touched_files' not in raw
print(json.dumps({
 'passing_result_preserves_outcome_provenance':'pass','failed_result_preserves_outcome_provenance':'pass',
 'missing_required_test_rejected':'pass','undeclared_test_rejected':'pass','tampered_request_rejected':'pass',
 'missing_outcome_provenance_rejected':'pass','result_tamper_detected':'pass','false_validation_claim_rejected':'pass',
 'false_promotion_claim_rejected':'pass','privacy_minimised_learning_event':'pass'
},indent=2))
