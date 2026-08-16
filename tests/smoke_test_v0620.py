import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_promotion_readiness import LearnedPromotionReadinessGate

def seal(value,key):
    material=dict(value)
    material.pop(key,None)
    value[key]=hashlib.sha256(json.dumps(material,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return value

baseline="e577bcf146a6da36bef5b0fecbba8b4d0a5403d5"
request=seal({"schema_version":1,"baseline_commit":baseline,"target_branch":"agent/cognitive-v0.62","snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64,"proposal_id":"sealed-1","required_test_ids":["compile","smoke"],"execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"learned_preflight_provenance_bound":True,"learned_stage_readiness_checked":True,"learned_preflight_provenance_fingerprint":"d"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"e"*64,"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"f"*64,"sealed_recipe_fingerprint":"1"*64},"request_fingerprint")
result=seal({"schema_version":1,"request_fingerprint":request["request_fingerprint"],"baseline_commit":baseline,"target_branch":request["target_branch"],"proposal_id":"sealed-1","snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64,"required_test_ids":["compile","smoke"],"test_results":[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"}],"validation_status":"passed","all_required_tests_reported":True,"learned_preflight_provenance_bound":True,"learned_stage_readiness_checked":True,"learned_preflight_provenance_fingerprint":"d"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"e"*64,"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"f"*64,"sealed_recipe_fingerprint":"1"*64,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,"merge_authority":False,"promotion_authority":False},"result_fingerprint")

gate=LearnedPromotionReadinessGate()
decision=gate.validate(request,result,current_baseline_commit=baseline)
assert decision.ready_for_reviewed_promotion is True
assert decision.merge_authority is False
assert decision.promotion_authority is False

failed=json.loads(json.dumps(result))
failed["test_results"][1]["status"]="failed"
failed["validation_status"]="failed"
seal(failed,"result_fingerprint")
assert "validation_not_passed" in gate.validate(request,failed,current_baseline_commit=baseline).reasons

changed=json.loads(json.dumps(result))
changed["learned_recipe_fingerprint"]="2"*64
seal(changed,"result_fingerprint")
assert "request_result_learned_recipe_fingerprint_mismatch" in gate.validate(request,changed,current_baseline_commit=baseline).reasons

print("v0.62 smoke: PASS")
