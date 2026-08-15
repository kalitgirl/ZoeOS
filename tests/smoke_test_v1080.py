import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.approved_preflight_inspection import ApprovedPreflightInspection as I,ApprovedPreflightInspectionError as E
def c(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
BASE="7b19a3799506a927795720e1c872c15c43fa6095"
def b(decision="approved"):
 x={"schema_version":1,"draft_recipe_fingerprint":"a"*64,"approval_fingerprint":"b"*64,"trusted_scope_catalog_fingerprint":"c"*64,"touched_files":["tests/test_smoke_regression.py"],"required_test_ids":["compile","smoke"],"decision":decision,"approved_for_preflight_preparation":decision=="approved","execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}; x["preflight_review_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
def s(files=None,tests=None,base=BASE):
 x={"schema_version":1,"baseline_commit":base,"present_files":["tests/test_smoke_regression.py"] if files is None else files,"registered_test_ids":["compile","smoke"] if tests is None else tests,"commands_executed":False,"files_modified":False}; x["snapshot_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
i=I(); ok=i.build(b(),s(),expected_baseline_commit=BASE,component_version="1.08.0"); assert i.verify(ok).ok and ok["scope_ready_for_separate_preflight_review"] is True
miss=i.build(b(),s(files=[],tests=["compile"]),expected_baseline_commit=BASE,component_version="1.08.0"); assert i.verify(miss).ok and miss["missing_files"] and miss["missing_test_ids"]==["smoke"]
for bb,ss,needle in [(b("rejected"),s(),"review_decision_must_be_approved"),(b(),s(base="0"*40),"baseline_commit_mismatch")]:
 try:i.build(bb,ss,expected_baseline_commit=BASE,component_version="1.08.0");raise AssertionError("accepted")
 except E as e:assert needle in str(e)
bad=b();bad["required_test_ids"]=["smoke"]
try:i.build(bad,s(),expected_baseline_commit=BASE,component_version="1.08.0");raise AssertionError("tamper accepted")
except E as e:assert "preflight_review_fingerprint_mismatch" in str(e)
bad=s();bad["commands_executed"]=True;bad.pop("snapshot_fingerprint");bad["snapshot_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:i.build(b(),bad,expected_baseline_commit=BASE,component_version="1.08.0");raise AssertionError("execution accepted")
except E as e:assert "commands_executed_must_be_false" in str(e)
try:i.build(b(),s(files=["../outside.py"]),expected_baseline_commit=BASE,component_version="1.08.0");raise AssertionError("escape accepted")
except E as e:assert str(e)=="inspection_path_escape"
false=dict(miss);false["scope_ready_for_separate_preflight_review"]=True;false.pop("inspection_fingerprint");false["inspection_fingerprint"]=hashlib.sha256(c(false)).hexdigest();assert "scope_readiness_false_claim" in i.verify(false).reasons
auth=dict(ok);auth["merge_authority"]=True;auth.pop("inspection_fingerprint");auth["inspection_fingerprint"]=hashlib.sha256(c(auth)).hexdigest();assert "merge_authority_must_be_false" in i.verify(auth).reasons
print(json.dumps({"approved_review_can_inspect_exact_baseline":"pass","complete_scope_reports_ready":"pass","missing_scope_reported_factually":"pass","rejected_review_rejected":"pass","baseline_drift_rejected":"pass","tampered_binding_rejected":"pass","command_execution_attestation_rejected":"pass","path_escape_rejected":"pass","false_readiness_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
