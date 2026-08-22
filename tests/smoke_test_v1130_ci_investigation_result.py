import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.ci_investigation_result import CIInvestigationResult as B,CIInvestigationResultError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def plan():
 p={"schema_version":1,"component_version":"1.12.0","source":"review_bound_ci_hardening_approval","review_binding_fingerprint":"a"*64,"planner_fingerprint":"b"*64,"summary_fingerprint":"c"*64,"proposal_fingerprint":"d"*64,"proposal_id":"ci-hardening-123","lesson_key":"ci_failure:Run ZoeOS regression smoke tests","failed_step":"Run ZoeOS regression smoke tests","distinct_run_count":2,"trusted_investigation_catalog_fingerprint":"e"*64,"investigation_id":"ci-investigation:regression-smoke","inspect_files":[".github/workflows/zoeos-runtime-validation.yml","tests/test_smoke_regression.py"],"inspect_artifacts":["workflow job annotations"],"review_questions":["Which smoke test failed?"],"plan_kind":"reviewable_ci_investigation","plan_only":True,"required_review":True,"advisory_only":True,"executable":False,"commands":[],"write_actions_allowed":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}; p["investigation_plan_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
b=B()
def obs(status,evidence="e"):
 return {"findings":[{"finding_id":"f","status":status,"evidence":evidence}],"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False}
a=b.build(plan(),obs("confirmed"),component_version="1.13.0"); assert b.verify(a).ok and a["overall_finding"]=="confirmed_issue"
n=b.build(plan(),obs("not_found"),component_version="1.13.0"); assert b.verify(n).ok and n["overall_finding"]=="no_issue_found"
i=b.build(plan(),obs("inconclusive"),component_version="1.13.0"); assert b.verify(i).ok and i["overall_finding"]=="inconclusive"
a2=b.build(plan(),obs("confirmed"),component_version="1.13.0"); assert a2["dedupe_key"]==a["dedupe_key"] and a2["investigation_result_fingerprint"]==a["investigation_result_fingerprint"]
bad=plan(); bad["failed_step"]="Checkout"
try: b.build(bad,obs("confirmed"),component_version="1.13.0"); raise AssertionError()
except E as x: assert "investigation_plan_fingerprint_mismatch" in str(x)
try:
 b.build(plan(),{"findings":[{"finding_id":"x","status":"confirmed","evidence":"a"},{"finding_id":"x","status":"not_found","evidence":"b"}],"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False},component_version="1.13.0"); raise AssertionError()
except E as x: assert "duplicate_finding_id:x" in str(x)
try:
 b.build(plan(),{"findings":[{"finding_id":"x","status":"confirmed","evidence":"x"}],"commands_executed_by_component":True,"files_modified_by_component":False,"github_writes_performed_by_component":False},component_version="1.13.0"); raise AssertionError()
except E as x: assert "commands_executed_by_component_must_be_false" in str(x)
changed=dict(a); changed["overall_finding"]="no_issue_found"; assert "investigation_result_fingerprint_mismatch" in b.verify(changed).reasons
false=dict(a); false["overall_finding"]="no_issue_found"; false.pop("investigation_result_fingerprint"); false["investigation_result_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "overall_finding_false_claim" in b.verify(false).reasons
auth=dict(a); auth["merge_authority"]=True; auth.pop("investigation_result_fingerprint"); auth["investigation_result_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"confirmed_observation_creates_sealed_result":"pass","no_issue_found_is_recorded_factually":"pass","inconclusive_result_is_recorded_factually":"pass","same_facts_dedupe_deterministically":"pass","tampered_plan_rejected":"pass","duplicate_finding_ids_rejected":"pass","component_side_command_claim_rejected":"pass","result_tamper_detected":"pass","false_overall_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
