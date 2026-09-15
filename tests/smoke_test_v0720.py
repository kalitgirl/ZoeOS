import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_trusted_staging_request import OutcomeTrustedStagingRequest,OutcomeTrustedStagingRequestError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline='c412ad024fd7b8648e9778b124ce2824f4b8431b'; snapshot='a'*64
e={'schema_version':1,'system_version':'0.71.0','baseline_commit':baseline,'proposal_id':'sealed-1','snapshot_fingerprint':snapshot,'plan_fingerprint':'b'*64,'touched_files':['tests/x.py','zoeos_integration/x.py'],'required_tests':['compile','smoke'],'preflight_ready_to_stage':True,'execution_authority':False,'claims_executed':False,'claims_promoted':False,'outcome_preflight_provenance_bound':True,'outcome_preflight_provenance_fingerprint':'c'*64,'original_learned_proposal_id':'learned-1','learned_recipe_fingerprint':'d'*64,'learned_failure_key':'promotion_release_not_observed','catalog_fingerprint':'e'*64,'sealed_recipe_fingerprint':'f'*64}
e['evidence_fingerprint']=hashlib.sha256(c(e)).hexdigest()
d={'ready_for_trusted_staging':True,'reasons':[],'evidence_fingerprint':e['evidence_fingerprint'],'outcome_preflight_provenance_fingerprint':'c'*64,'baseline_commit':baseline,'touched_files':tuple(sorted(e['touched_files'])),'required_tests':tuple(sorted(e['required_tests'])),'execution_authority':False}
b=OutcomeTrustedStagingRequest(trusted_test_ids={'compile','smoke'})
r=b.build(d,e,target_branch='agent/cognitive-v0.72-outcome-trusted-staging',component_version='0.72.0')
assert b.verify(r).ok
assert r['snapshot_fingerprint']==snapshot
assert r['outcome_preflight_provenance_fingerprint']=='c'*64
assert r['outcome_stage_readiness_checked'] is True
assert r['execution_authority'] is False and r['merge_authority'] is False and r['promotion_authority'] is False
assert 'snapshot_fingerprint' not in d
for field,value,reason in [('evidence_fingerprint','0'*64,'outcome_evidence_fingerprint_mismatch'),('outcome_preflight_provenance_fingerprint','1'*64,'outcome_preflight_provenance_fingerprint_mismatch'),('baseline_commit','other','outcome_baseline_commit_mismatch')]:
    x=dict(d); x[field]=value
    try: b.build(x,e,target_branch='agent/x',component_version='0.72.0'); raise AssertionError
    except OutcomeTrustedStagingRequestError as exc: assert reason in str(exc)
x=dict(d); x['touched_files']=['zoeos_integration/x.py']
try: b.build(x,e,target_branch='agent/x',component_version='0.72.0'); raise AssertionError
except OutcomeTrustedStagingRequestError as exc: assert 'outcome_touched_files_mismatch' in str(exc)
x=dict(d); x['required_tests']=['compile']
try: b.build(x,e,target_branch='agent/x',component_version='0.72.0'); raise AssertionError
except OutcomeTrustedStagingRequestError as exc: assert 'outcome_required_tests_mismatch' in str(exc)
x=dict(d); x['ready_for_trusted_staging']=False
try: b.build(x,e,target_branch='agent/x',component_version='0.72.0'); raise AssertionError
except OutcomeTrustedStagingRequestError as exc: assert 'outcome_stage_readiness_not_passed' in str(exc)
tam=dict(r); tam['learned_failure_key']='evil'
assert 'request_fingerprint_mismatch' in b.verify(tam).reasons
auth=dict(r); auth['merge_authority']=True; auth.pop('request_fingerprint'); auth['request_fingerprint']=hashlib.sha256(c(auth)).hexdigest()
assert 'merge_authority_must_be_false' in b.verify(auth).reasons
missing=dict(r); missing['outcome_preflight_provenance_fingerprint']=None; missing.pop('request_fingerprint'); missing['request_fingerprint']=hashlib.sha256(c(missing)).hexdigest()
assert 'outcome_preflight_provenance_fingerprint_required' in b.verify(missing).reasons
print(json.dumps({'v071_readiness_adapted_without_invented_state':'pass','sealed_snapshot_preserved':'pass','outcome_provenance_carried_forward':'pass','evidence_drift_rejected':'pass','provenance_drift_rejected':'pass','baseline_drift_rejected':'pass','file_scope_drift_rejected':'pass','test_scope_drift_rejected':'pass','blocked_readiness_rejected':'pass','request_tamper_detected':'pass','authority_escalation_rejected':'pass','missing_provenance_rejected':'pass'},indent=2))
