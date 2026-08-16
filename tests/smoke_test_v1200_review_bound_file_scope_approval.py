import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.review_bound_file_scope_approval import ReviewBoundFileScopeApproval as Binder,ReviewBoundFileScopeApprovalError as Error
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def proposal():
    p={"schema_version":1,"component_version":"1.19.0","source":"review_bound_hypothesis_detail_approval","detail_review_fingerprint":"a"*64,"hypothesis_detail_fingerprint":"b"*64,"review_binding_fingerprint":"c"*64,"planner_fingerprint":"d"*64,"summary_fingerprint":"e"*64,"proposal_fingerprint":"f"*64,"finding_id":"smoke-regression-contract","hypothesis_id":"hypothesis:smoke-contract-drift","trusted_scope_catalog_fingerprint":"1"*64,"scope_id":"scope:smoke-contract-review","candidate_files":[".github/workflows/zoeos-runtime-validation.yml","tests/test_smoke_regression.py"],"required_test_ids":["compile","smoke"],"scope_rationale":"Predeclared reviewed scope.","proposal_kind":"reviewable_file_scope_for_fix_hypothesis","proposal_only":True,"required_review":True,"advisory_only":True,"executable":False,"commands":[],"patches":[],"write_actions":[],"claims_files_modified":False,"review_required_before_scope_acceptance":True,"review_required_before_any_code_change":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
    p["file_scope_proposal_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
b=Binder(); p=proposal()
approved=b.build(p,reviewer_id="reviewer:kali",decision="approved",review_note="Approve exact scope for change-plan preparation only.",component_version="1.20.0")
assert b.verify(approved).ok
assert approved["approved_for_change_plan_preparation"] is True
assert approved["scope_is_frozen"] is True
assert approved["approved_candidate_files"]==[".github/workflows/zoeos-runtime-validation.yml","tests/test_smoke_regression.py"]
assert approved["approved_required_test_ids"]==["compile","smoke"]
assert approved["commands"]==[] and approved["patches"]==[] and approved["write_actions"]==[]
assert approved["claims_files_modified"] is False
rejected=b.build(proposal(),reviewer_id="reviewer:kali",decision="rejected",component_version="1.20.0")
assert b.verify(rejected).ok and rejected["approved_for_change_plan_preparation"] is False
same=b.build(proposal(),reviewer_id="reviewer:kali",decision="approved",review_note="Approve exact scope for change-plan preparation only.",component_version="1.20.0")
assert same["scope_review_fingerprint"]==approved["scope_review_fingerprint"]
bad=proposal(); bad["candidate_files"]=["foo.py"]
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.20.0"); raise AssertionError("tampered accepted")
except Error as e: assert "file_scope_proposal_fingerprint_mismatch" in str(e)
bad=proposal(); bad["executable"]=True; bad.pop("file_scope_proposal_fingerprint"); bad["file_scope_proposal_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.20.0"); raise AssertionError("exec accepted")
except Error as e: assert "executable_must_be_false" in str(e)
bad=proposal(); bad["commands"]=["pytest -q"]; bad.pop("file_scope_proposal_fingerprint"); bad["file_scope_proposal_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.20.0"); raise AssertionError("command accepted")
except Error as e: assert "commands_must_be_empty" in str(e)
bad=proposal(); bad["candidate_files"]=["../outside.py"]; bad.pop("file_scope_proposal_fingerprint"); bad["file_scope_proposal_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.20.0"); raise AssertionError("escape accepted")
except Error as e: assert str(e)=="reviewed_scope_path_escape"
changed=dict(approved); changed["approved_candidate_files"]=["foo.py"]
assert "scope_review_fingerprint_mismatch" in b.verify(changed).reasons
commanded=dict(approved); commanded["commands"]=["pytest -q"]; commanded.pop("scope_review_fingerprint"); commanded["scope_review_fingerprint"]=hashlib.sha256(c(commanded)).hexdigest()
assert "commands_must_be_empty" in b.verify(commanded).reasons
modified=dict(approved); modified["claims_files_modified"]=True; modified.pop("scope_review_fingerprint"); modified["scope_review_fingerprint"]=hashlib.sha256(c(modified)).hexdigest()
assert "claims_files_modified_must_be_false" in b.verify(modified).reasons
authority=dict(approved); authority["merge_authority"]=True; authority.pop("scope_review_fingerprint"); authority["scope_review_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({"approved_review_binds_exact_file_scope":"pass","rejected_review_grants_no_change_plan_permission":"pass","scope_review_is_deterministic":"pass","tampered_source_proposal_rejected":"pass","executable_source_proposal_rejected":"pass","commanded_source_proposal_rejected":"pass","path_escape_rejected":"pass","binding_tamper_detected":"pass","resealed_command_or_modification_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
