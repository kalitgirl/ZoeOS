import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.approval_bound_regression_recipe_draft import ApprovalBoundRegressionRecipeDraft as B,ApprovalBoundRegressionRecipeDraftError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def approval(decision="approved"):
 a={"schema_version":1,"component_version":"1.05.0","planner_fingerprint":"a"*64,"summary_fingerprint":"b"*64,"proposal_id":"regression-1234567890abcdef","proposal_fingerprint":"c"*64,"lesson_key":"validated_self_change_failed:smoke","focus_test_ids":["smoke"],"distinct_event_count":3,"reviewer_id":"reviewer:kali","decision":decision,"review_note":"Prepare recipe only.","approved_for_regression_recipe_preparation":decision=="approved","regression_recipe_preparation_only":True,"review_required_for_any_future_change":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}; a["approval_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a
def catalog():
 x={"schema_version":1,"component_version":"1.06.0","commands_allowed":False,"arbitrary_paths_allowed":False,"scopes":{"smoke":{"scope_id":"scope:smoke-regression","touched_files":["tests/test_smoke_regression.py"],"required_test_ids":["compile","smoke"]}}}; x["catalog_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
b=B(); r=b.build(approval(),catalog(),component_version="1.06.0"); assert b.verify(r).ok and r["commands"]==[] and r["executable"] is False
def reject(a,cat,needle):
 try: b.build(a,cat,component_version="1.06.0"); raise AssertionError("accepted")
 except E as e: assert needle in str(e)
reject(approval("rejected"),catalog(),"approval_decision_must_be_approved")
a=approval(); a["focus_test_ids"]=["unknown"]; a.pop("approval_fingerprint"); a["approval_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); reject(a,catalog(),"unmapped_focus_test_id:unknown")
bad=catalog(); bad["commands_allowed"]=True; reject(approval(),bad,"catalog_fingerprint_mismatch")
bad=catalog(); bad["commands_allowed"]=True; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(approval(),bad,"catalog_commands_allowed_must_be_false")
bad=catalog(); bad["scopes"]["smoke"]["touched_files"]=["../outside.py"]; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(approval(),bad,"recipe_scope_path_escape")
bad=catalog(); bad["scopes"]["smoke"]["required_test_ids"]=["compile"]; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); reject(approval(),bad,"focus_test_must_remain_required:smoke")
x=dict(r); x["commands"]=["pytest -q"]; assert "draft_recipe_fingerprint_mismatch" in b.verify(x).reasons
x=dict(r); x["executable"]=True; x.pop("draft_recipe_fingerprint"); x["draft_recipe_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "executable_must_be_false" in b.verify(x).reasons
x=dict(r); x["claims_modified_code"]=True; x.pop("draft_recipe_fingerprint"); x["draft_recipe_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "claims_modified_code_must_be_false" in b.verify(x).reasons
print(json.dumps({"approved_review_creates_draft_recipe":"pass","trusted_catalog_controls_scope":"pass","rejected_review_rejected":"pass","unmapped_test_cannot_invent_scope":"pass","tampered_or_command_catalog_rejected":"pass","path_escape_rejected":"pass","focus_test_cannot_be_dropped":"pass","draft_tamper_detected":"pass","executable_escalation_rejected":"pass","false_modification_claim_rejected":"pass"},indent=2))
