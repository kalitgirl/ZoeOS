import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.distinct_recurrence_promotion_readiness import DistinctRecurrencePromotionReadinessGate
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="ee313bf2458c37f8ee463c574a1b65a30f2b50f5"
req={"schema_version":1,"component_version":"0.86.0","baseline_commit":baseline,"target_branch":"agent/cognitive-v0.86-distinct-recurrence-staging-request","evidence_fingerprint":"a"*64,"distinct_recurrence_provenance_bound":True,"distinct_recurrence_provenance_fingerprint":"b"*64,"dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":2,"distinct_outcome_count":2,"source_outcome_fingerprints":["1"*64,"2"*64],"source_learning_record_hashes":["3"*64,"4"*64],"learning_ledger_tip_hash":"5"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"6"*64,"learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1","sealed_recipe_fingerprint":"7"*64,"snapshot_fingerprint":"8"*64,"plan_fingerprint":"9"*64,"touched_files":["tests/x.py","zoeos_integration/x.py"],"required_test_ids":["compile","smoke"],"distinct_recurrence_stage_readiness_checked":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
req["request_fingerprint"]=hashlib.sha256(c(req)).hexdigest()
res={"schema_version":1,"component_version":"0.87.0","request_fingerprint":req["request_fingerprint"],"baseline_commit":baseline,"target_branch":req["target_branch"],"evidence_fingerprint":"a"*64,"distinct_recurrence_provenance_bound":True,"distinct_recurrence_provenance_fingerprint":"b"*64,"dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":2,"distinct_outcome_count":2,"source_outcome_fingerprints":["1"*64,"2"*64],"source_learning_record_hashes":["3"*64,"4"*64],"learning_ledger_tip_hash":"5"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"6"*64,"learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1","sealed_recipe_fingerprint":"7"*64,"snapshot_fingerprint":"8"*64,"plan_fingerprint":"9"*64,"runner_id":"trusted-runner","required_test_ids":["compile","smoke"],"test_results":[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"}],"validation_status":"passed","all_required_tests_reported":True,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,"merge_authority":False,"promotion_authority":False}
res["result_fingerprint"]=hashlib.sha256(c(res)).hexdigest()
g=DistinctRecurrencePromotionReadinessGate()
d=g.validate(req,res,current_baseline_commit=baseline)
assert d.ready_for_reviewed_promotion is True and d.distinct_outcome_count==2 and d.merge_authority is False and d.promotion_authority is False
failed=json.loads(json.dumps(res)); failed["test_results"][1]["status"]="failed"; failed["validation_status"]="failed"; failed.pop("result_fingerprint"); failed["result_fingerprint"]=hashlib.sha256(c(failed)).hexdigest()
assert "validation_not_passed" in g.validate(req,failed,current_baseline_commit=baseline).reasons
assert "current_baseline_commit_mismatch" in g.validate(req,res,current_baseline_commit="0"*40).reasons
replay=json.loads(json.dumps(res)); replay["source_outcome_fingerprints"]=["1"*64,"1"*64]; replay.pop("result_fingerprint"); replay["result_fingerprint"]=hashlib.sha256(c(replay)).hexdigest()
assert "result_duplicate_source_outcome_fingerprint" in g.validate(req,replay,current_baseline_commit=baseline).reasons
drift=json.loads(json.dumps(res)); drift["distinct_recurrence_provenance_fingerprint"]="c"*64; drift.pop("result_fingerprint"); drift["result_fingerprint"]=hashlib.sha256(c(drift)).hexdigest()
assert "request_result_distinct_recurrence_provenance_mismatch" in g.validate(req,drift,current_baseline_commit=baseline).reasons
drift=json.loads(json.dumps(res)); drift["learned_recipe_fingerprint"]="d"*64; drift.pop("result_fingerprint"); drift["result_fingerprint"]=hashlib.sha256(c(drift)).hexdigest()
assert "request_result_learned_recipe_mismatch" in g.validate(req,drift,current_baseline_commit=baseline).reasons
tam=dict(req); tam["learned_failure_key"]="evil"
assert "request_fingerprint_mismatch" in g.validate(tam,res,current_baseline_commit=baseline).reasons
false=json.loads(json.dumps(res)); false["claims_promoted"]=True; false.pop("result_fingerprint"); false["result_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "result_claims_promoted_must_be_false" in g.validate(req,false,current_baseline_commit=baseline).reasons
print(json.dumps({"matching_request_result_allows_readiness":"pass","failed_validation_rejected":"pass","current_baseline_drift_rejected":"pass","replayed_source_outcomes_rejected":"pass","distinct_recurrence_provenance_drift_rejected":"pass","learned_recipe_lineage_drift_rejected":"pass","request_tamper_detected":"pass","false_promotion_claim_rejected":"pass","no_merge_or_promotion_authority":"pass"},indent=2))
