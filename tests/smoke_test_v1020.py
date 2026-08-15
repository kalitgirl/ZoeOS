import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.validation_learning_event import ValidationLearningEvent,ValidationLearningEventError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def result(status):
 rows=[{"test_id":k,"status":v} for k,v in status.items()]; passed=bool(rows) and all(x["status"]=="passed" for x in rows); r={"schema_version":1,"component_version":"1.01.0","request_fingerprint":"a"*64,"proof_bound_stage_readiness_fingerprint":"b"*64,"proof_bound_preflight_provenance_fingerprint":"c"*64,"evidence_fingerprint":"d"*64,"distinct_recurrence_proof_fingerprint":"e"*64,"learned_recipe_fingerprint":"f"*64,"baseline_commit":"4759b6011b42743eb3be4c12883b4450398b3aa8","snapshot_fingerprint":"1"*64,"required_test_ids":list(status),"test_results":rows,"validation_passed":passed,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}; r["validation_result_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
b=ValidationLearningEvent(); s=b.build(result({"compile":"passed","smoke":"passed"}),component_version="1.02.0"); assert b.verify(s).ok and s["outcome"]=="validation_success"
f=b.build(result({"compile":"passed","smoke":"failed"}),component_version="1.02.0"); assert b.verify(f).ok and f["failed_test_ids"]==["smoke"] and f["next_safe_action"]=="prepare_regression_review"
f2=b.build(result({"compile":"passed","smoke":"failed"}),component_version="1.02.0"); assert f2["dedupe_key"]==f["dedupe_key"] and f2["learning_event_fingerprint"]==f["learning_event_fingerprint"]
f3=b.build(result({"compile":"failed","smoke":"failed"}),component_version="1.02.0"); assert f3["dedupe_key"]!=f["dedupe_key"]
t=result({"compile":"passed","smoke":"passed"}); t["validation_passed"]=False
try: b.build(t,component_version="1.02.0"); raise AssertionError("tamper accepted")
except ValidationLearningEventError as e: assert "validation_result_fingerprint_mismatch" in str(e)
x=dict(s); x["next_safe_action"]="auto_merge"; assert "learning_event_fingerprint_mismatch" in b.verify(x).reasons
x=dict(s); x["promotion_authority"]=True; x.pop("learning_event_fingerprint"); x["learning_event_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "promotion_authority_must_be_false" in b.verify(x).reasons
x=dict(s); x["failed_test_ids"]=["smoke"]; ident={"validation_result_fingerprint":x["validation_result_fingerprint"],"outcome":x["outcome"],"failed_test_ids":["smoke"]}; x["dedupe_key"]=hashlib.sha256(c(ident)).hexdigest(); x.pop("learning_event_fingerprint"); x["learning_event_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "success_must_not_have_failed_tests" in b.verify(x).reasons
print(json.dumps({"success_becomes_learning_event":"pass","failure_becomes_learning_event":"pass","failed_test_ids_preserved":"pass","same_result_dedupes":"pass","different_failures_distinct":"pass","tampered_validation_rejected":"pass","event_tamper_detected":"pass","authority_escalation_rejected":"pass","false_success_rejected":"pass"},indent=2))
