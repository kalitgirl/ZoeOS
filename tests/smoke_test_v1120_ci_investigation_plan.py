import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.ci_investigation_plan import CIInvestigationPlan as B,CIInvestigationPlanError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def binding(decision="approved"):
 b={"schema_version":1,"component_version":"1.11.0","source":"recurring_ci_failure_planner","planner_fingerprint":"a"*64,"summary_fingerprint":"b"*64,"proposal_id":"ci-hardening-123","proposal_fingerprint":"c"*64,"lesson_key":"ci_failure:Run ZoeOS regression smoke tests","failed_step":"Run ZoeOS regression smoke tests","distinct_run_count":2,"head_shas":["1"*40,"2"*40],"reviewer_id":"reviewer:kali","decision":decision,"review_note":"","approved_for_investigation_plan_preparation":decision=="approved","investigation_plan_preparation_only":True,"review_required_before_any_code_change":True,"advisory_only":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
 b["review_binding_fingerprint"]=hashlib.sha256(c(b)).hexdigest(); return b
def catalog():
 x={"schema_version":1,"component_version":"1.12.0","commands_allowed":False,"arbitrary_paths_allowed":False,"write_actions_allowed":False,"entries":{"Run ZoeOS regression smoke tests":{"investigation_id":"ci-investigation:regression-smoke","inspect_files":[".github/workflows/zoeos-runtime-validation.yml","tests/test_smoke_regression.py"],"inspect_artifacts":["workflow job annotations","test failure summary"],"review_questions":["Which declared smoke test failed?","Did the workflow invoke the expected test contract?","Is the failure caused by product code, test drift, or workflow drift?"],"commands":[],"write_actions_allowed":False}}}
 x["catalog_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
b=B(); p=b.build(binding(),catalog(),component_version="1.12.0")
assert b.verify(p).ok and p["plan_only"] and p["executable"] is False and p["commands"]==[] and p["write_actions_allowed"] is False
assert b.build(binding(),catalog(),component_version="1.12.0")["investigation_plan_fingerprint"]==p["investigation_plan_fingerprint"]
def reject(bb,cc,needle):
 try: b.build(bb,cc,component_version="1.12.0"); raise AssertionError("accepted")
 except E as e: assert needle in str(e)
reject(binding("rejected"),catalog(),"review_decision_must_be_approved")
bad=binding(); bad["failed_step"]="Unknown"; bad.pop("review_binding_fingerprint"); bad["review_binding_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(bad,catalog(),"trusted_investigation_mapping_required")
bad=catalog(); bad["commands_allowed"]=True; reject(binding(),bad,"catalog_fingerprint_mismatch")
bad=catalog(); bad["commands_allowed"]=True; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(binding(),bad,"catalog_commands_allowed_must_be_false")
bad=catalog(); bad["entries"]["Run ZoeOS regression smoke tests"]["commands"]=["pytest -q"]; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(binding(),bad,"investigation_commands_must_be_empty")
bad=catalog(); bad["entries"]["Run ZoeOS regression smoke tests"]["inspect_files"]=["../outside.py"]; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(binding(),bad,"investigation_path_escape")
changed=dict(p); changed["review_questions"]=["Just fix it"]; assert "investigation_plan_fingerprint_mismatch" in b.verify(changed).reasons
x=dict(p); x["executable"]=True; x.pop("investigation_plan_fingerprint"); x["investigation_plan_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "executable_must_be_false" in b.verify(x).reasons
x=dict(p); x["claims_modified_code"]=True; x.pop("investigation_plan_fingerprint"); x["investigation_plan_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "claims_modified_code_must_be_false" in b.verify(x).reasons
print(json.dumps({"approved_review_creates_bounded_investigation_plan":"pass","plan_is_deterministic":"pass","rejected_review_rejected":"pass","unmapped_failed_step_cannot_invent_investigation":"pass","tampered_catalog_rejected":"pass","command_enabled_catalog_rejected":"pass","commanded_investigation_rejected":"pass","path_escape_rejected":"pass","plan_tamper_detected":"pass","executable_or_write_escalation_rejected":"pass"},indent=2))
