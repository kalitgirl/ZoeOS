import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_validation_result import LearnedValidationResultRecorder,LearnedValidationResultError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
r={"schema_version":1,"component_version":"0.60.0","baseline_commit":"fbf46960d54399dd147d3faf519ec45be130643a","target_branch":"agent/cognitive-v0.61","evidence_fingerprint":"a"*64,"snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64,"proposal_id":"sealed-1","touched_files":["tests/x.py"],"required_test_ids":["compile","smoke"],"execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"learned_preflight_provenance_bound":True,"learned_preflight_provenance_fingerprint":"d"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"e"*64,"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"f"*64,"sealed_recipe_fingerprint":"1"*64,"learned_stage_readiness_checked":True}
r["request_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
b=LearnedValidationResultRecorder()
p=b.build(r,[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"}],runner_id="trusted-runner",component_version="0.61.0")
assert b.verify(p).ok and p["validation_status"]=="passed"
f=b.build(r,[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"failed"}],runner_id="trusted-runner",component_version="0.61.0")
assert b.verify(f).ok and f["validation_status"]=="failed" and f["learned_preflight_provenance_fingerprint"]=="d"*64
try:
    b.build(r,[{"test_id":"compile","status":"passed"}],runner_id="x",component_version="0.61.0")
    raise AssertionError
except LearnedValidationResultError as e: assert "missing_test_result:smoke" in str(e)
try:
    b.build(r,[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"},{"test_id":"extra","status":"passed"}],runner_id="x",component_version="0.61.0")
    raise AssertionError
except LearnedValidationResultError as e: assert "undeclared_test_result:extra" in str(e)
tam=dict(r); tam["learned_failure_key"]="evil"
try:
    b.build(tam,[{"test_id":"compile","status":"passed"},{"test_id":"smoke","status":"passed"}],runner_id="x",component_version="0.61.0")
    raise AssertionError
except LearnedValidationResultError as e: assert "request_fingerprint_mismatch" in str(e)
bad=dict(p); bad["claims_promoted"]=True; bad.pop("result_fingerprint"); bad["result_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
assert "claims_promoted_must_be_false" in b.verify(bad).reasons
print(json.dumps({"passing_result_preserves_lineage":"pass","failed_result_preserves_lineage":"pass","missing_test_rejected":"pass","undeclared_test_rejected":"pass","tampered_request_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
