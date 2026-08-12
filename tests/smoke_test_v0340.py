import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_readiness import PromotionReadinessGate

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="30d431ebea0cbb2b2ad5e7e3fde47aa3c0bece24"
request={
 "schema_version":1,"component_version":"0.32.0","baseline_commit":baseline,
 "target_branch":"feature/zoeos-cognitive-v0.34-promotion-readiness",
 "evidence_fingerprint":"a"*64,"snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64,
 "proposal_id":"promotion_readiness",
 "touched_files":["zoeos_integration/promotion_readiness.py","tests/smoke_test_v0340.py"],
 "required_test_ids":["compile","smoke"],
 "allowed_operations":["verify_exact_baseline","verify_exact_snapshot","stage_declared_files_only","run_registered_test_ids_only","produce_validation_result"],
 "forbidden_operations":["execute_manifest_commands","execute_shell_from_project_data","stage_undeclared_files","skip_declared_tests","force_push","merge_without_validation","claim_success_before_tests_pass"],
 "execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,
}
request["request_fingerprint"]=hashlib.sha256(canonical(request)).hexdigest()
result={
 "schema_version":1,"component_version":"0.33.0","request_fingerprint":request["request_fingerprint"],
 "baseline_commit":baseline,"target_branch":request["target_branch"],"runner_id":"trusted-ci",
 "required_test_ids":["compile","smoke"],
 "test_results":[{"test_id":"compile","status":"passed","duration_ms":10},{"test_id":"smoke","status":"passed","duration_ms":20}],
 "validation_status":"passed","all_required_tests_reported":True,
 "claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,
 "merge_authority":False,"promotion_authority":False,
}
result["result_fingerprint"]=hashlib.sha256(canonical(result)).hexdigest()

gate=PromotionReadinessGate()
ok=gate.validate(request,result,current_baseline_commit=baseline)
assert ok.ready_for_reviewed_promotion is True and ok.reasons==()
assert ok.merge_authority is False and ok.promotion_authority is False

failed=json.loads(json.dumps(result)); failed["test_results"][1]["status"]="failed"; failed["validation_status"]="failed"
m=dict(failed); m.pop("result_fingerprint"); failed["result_fingerprint"]=hashlib.sha256(canonical(m)).hexdigest()
blocked=gate.validate(request,failed,current_baseline_commit=baseline)
assert not blocked.ready_for_reviewed_promotion and "validation_not_passed" in blocked.reasons

stale=gate.validate(request,result,current_baseline_commit="newer")
assert not stale.ready_for_reviewed_promotion and "current_baseline_commit_mismatch" in stale.reasons

wrong=json.loads(json.dumps(result)); wrong["request_fingerprint"]="d"*64
m=dict(wrong); m.pop("result_fingerprint"); wrong["result_fingerprint"]=hashlib.sha256(canonical(m)).hexdigest()
blocked=gate.validate(request,wrong,current_baseline_commit=baseline)
assert not blocked.ready_for_reviewed_promotion and "request_result_fingerprint_mismatch" in blocked.reasons

tampered=dict(result); tampered["runner_id"]="fake"
blocked=gate.validate(request,tampered,current_baseline_commit=baseline)
assert not blocked.ready_for_reviewed_promotion and "result_fingerprint_mismatch" in blocked.reasons

false_authority=dict(request); false_authority["merge_authority"]=True
m=dict(false_authority); m.pop("request_fingerprint"); false_authority["request_fingerprint"]=hashlib.sha256(canonical(m)).hexdigest()
blocked=gate.validate(false_authority,result,current_baseline_commit=baseline)
assert not blocked.ready_for_reviewed_promotion and "request_merge_authority_must_be_false" in blocked.reasons

event=gate.learning_event(blocked)
assert event["outcome"]=="blocked" and event["advisory_only"] is True
assert "request_merge_authority_must_be_false" in event["failed_checks"]

print(json.dumps({
 "matching_passed_pair_ready":"pass","failed_validation_blocks_promotion":"pass",
 "stale_baseline_blocks_promotion":"pass","request_result_mismatch_rejected":"pass",
 "tampered_result_rejected":"pass","authority_escalation_rejected":"pass",
 "privacy_minimised_learning_event":"pass","gate_remains_advisory":"pass"
},indent=2))
