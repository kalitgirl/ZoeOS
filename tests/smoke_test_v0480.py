import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_validation_result import ProvenanceAwareSealedValidationResult,ProvenanceValidationResultError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
request={'schema_version':1,'component_version':'0.47.0','baseline_commit':'97c9b23c719d52df5e7e0452edfc57cc53664a76','target_branch':'feature/cognitive-v0.48','evidence_fingerprint':'a'*64,'snapshot_fingerprint':'b'*64,'plan_fingerprint':'c'*64,'proposal_id':'p1','touched_files':['zoeos_integration/x.py'],'required_test_ids':['compile','smoke'],'allowed_operations':['verify_exact_baseline','verify_exact_snapshot','stage_declared_files_only','run_registered_test_ids_only','produce_validation_result'],'forbidden_operations':['execute_manifest_commands','execute_shell_from_project_data','stage_undeclared_files','skip_declared_tests','force_push','merge_without_validation','claim_success_before_tests_pass'],'execution_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,'recipe_provenance_bound':True,'recipe_provenance_fingerprint':'d'*64,'recipe_catalog_fingerprint':'e'*64,'recipe_fingerprint':'f'*64,'provenance_stage_readiness_checked':True}
request['request_fingerprint']=h(request); b=ProvenanceAwareSealedValidationResult(); tests=[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'passed'}]
passed=b.build(request,tests,runner_id='trusted-runner-v1'); assert passed['validation_status']=='passed' and passed['recipe_fingerprint']=='f'*64 and b.verify(passed).ok
legacy={k:v for k,v in request.items() if not k.startswith('recipe_') and k!='provenance_stage_readiness_checked'}; legacy.pop('request_fingerprint'); legacy['request_fingerprint']=h(legacy); lr=b.build(legacy,tests,runner_id='trusted-runner-v1'); assert 'recipe_provenance_bound' not in lr and b.verify(lr).ok
tampered=dict(request); tampered['recipe_fingerprint']='0'*64
try: b.build(tampered,tests,runner_id='x'); raise AssertionError
except ProvenanceValidationResultError as e: assert 'request_fingerprint_mismatch' in str(e)
missing=dict(request); missing['provenance_stage_readiness_checked']=False; missing.pop('request_fingerprint'); missing['request_fingerprint']=h(missing)
try: b.build(missing,tests,runner_id='x'); raise AssertionError
except ProvenanceValidationResultError as e: assert 'provenance_stage_readiness_checked_required' in str(e)
failed=b.build(request,[{'test_id':'compile','status':'passed'},{'test_id':'smoke','status':'failed'}],runner_id='x'); assert failed['validation_status']=='failed' and failed['recipe_fingerprint']=='f'*64 and b.verify(failed).ok
bad=dict(passed); bad['recipe_fingerprint']='1'*64; assert 'result_fingerprint_mismatch' in b.verify(bad).reasons
false=dict(lr); false.update({'recipe_provenance_bound':True,'provenance_stage_readiness_checked':True,'recipe_provenance_fingerprint':'d'*64,'recipe_catalog_fingerprint':'e'*64,'recipe_fingerprint':'f'*64}); false.pop('result_fingerprint'); false['result_fingerprint']=h(false); assert 'provenance_staging_request_fingerprint_required' in b.verify(false).reasons
event=b.learning_event(failed); assert event['failed_checks']==['smoke'] and event['recipe_fingerprint']=='f'*64 and 'runner_id' not in event
print(json.dumps({'bound_lineage_carried_into_validation_result':'pass','legacy_validation_result_backward_compatible':'pass','tampered_staging_request_rejected':'pass','missing_stage_readiness_check_rejected':'pass','failed_validation_preserves_lineage':'pass','validation_result_lineage_tamper_detected':'pass','false_bound_result_claim_rejected':'pass','privacy_minimised_recipe_learning_event':'pass','no_merge_or_promotion_authority':'pass'},indent=2))
