import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_promotion_readiness import OutcomePromotionReadinessGate
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="eab9d1d6ae813e74bf7a4d873f6baf1c38f03006"
request={
 "schema_version":1,"component_version":"0.72.0","baseline_commit":baseline,
 "target_branch":"agent/cognitive-v0.74-outcome-promotion-readiness",
 "evidence_fingerprint":"a"*64,"snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64,
 "proposal_id":"sealed-1","touched_files":["tests/x.py"],"required_test_ids":["compile","smoke"],
 "execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,
 "outcome_preflight_provenance_bound":True,"outcome_preflight_provenance_fingerprint":"d"*64,
 "original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"e"*64,
 "learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"f"*64,
 "sealed_recipe_fingerprint":"1"*64,"outcome_stage_readiness_checked":True,
}
request["request_fingerprint"]=hashlib.sha256(c(request)).hexdigest()
result={
 "schema_version":1,"component_version":"0.73.0","request_fingerprint":request["request_fingerprint"],
 "baseline_commit":baseline,"target_branch":request["target_branch"],"proposal_id":"sealed-1",
 "snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64,"runner_id":"trusted-runner",
 "required_test_ids":["compile","smoke"],
 "test_results":[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"}],
 "validation_status":"passed","all_required_tests_reported":True,
 "outcome_preflight_provenance_bound":True,"outcome_preflight_provenance_fingerprint":"d"*64,
 "original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"e"*64,
 "learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"f"*64,
 "sealed_recipe_fingerprint":"1"*64,"outcome_stage_readiness_checked":True,
 "claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,
 "merge_authority":False,"promotion_authority":False,
}
result["result_fingerprint"]=hashlib.sha256(c(result)).hexdigest()
gate=OutcomePromotionReadinessGate()
d=gate.validate(request,result,current_baseline_commit=baseline)
assert d.ready_for_reviewed_promotion is True
assert d.merge_authority is False and d.promotion_authority is False
assert d.outcome_preflight_provenance_fingerprint=="d"*64
for key,value,reason in [
 ("outcome_preflight_provenance_fingerprint","2"*64,"request_result_outcome_preflight_provenance_fingerprint_mismatch"),
 ("learned_recipe_fingerprint","3"*64,"request_result_learned_recipe_fingerprint_mismatch"),
 ("learned_failure_key","other","request_result_learned_failure_key_mismatch"),
 ("catalog_fingerprint","4"*64,"request_result_catalog_fingerprint_mismatch"),
 ("sealed_recipe_fingerprint","5"*64,"request_result_sealed_recipe_fingerprint_mismatch"),
]:
    bad=json.loads(json.dumps(result)); bad[key]=value; bad.pop("result_fingerprint"); bad["result_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
    assert reason in gate.validate(request,bad,current_baseline_commit=baseline).reasons
failed=json.loads(json.dumps(result)); failed["test_results"][1]["status"]="failed"; failed["validation_status"]="failed"; failed.pop("result_fingerprint"); failed["result_fingerprint"]=hashlib.sha256(c(failed)).hexdigest()
assert "validation_not_passed" in gate.validate(request,failed,current_baseline_commit=baseline).reasons
assert "current_baseline_commit_mismatch" in gate.validate(request,result,current_baseline_commit="0"*40).reasons
tam=dict(request); tam["learned_failure_key"]="evil"
assert "request_fingerprint_mismatch" in gate.validate(tam,result,current_baseline_commit=baseline).reasons
bad=dict(result); bad["claims_promoted"]=True; bad.pop("result_fingerprint"); bad["result_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
assert "result_claims_promoted_must_be_false" in gate.validate(request,bad,current_baseline_commit=baseline).reasons
print(json.dumps({
 "matching_request_result_allows_promotion_readiness":"pass",
 "outcome_provenance_drift_rejected":"pass",
 "learned_recipe_drift_rejected":"pass",
 "learned_failure_key_drift_rejected":"pass",
 "catalog_and_recipe_seal_drift_rejected":"pass",
 "failed_validation_rejected":"pass",
 "current_baseline_drift_rejected":"pass",
 "request_tamper_detected":"pass",
 "false_promotion_claim_rejected":"pass",
 "no_merge_or_promotion_authority":"pass"
},indent=2))
