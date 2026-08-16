import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.review_bound_hypothesis_detail_approval import ReviewBoundHypothesisDetailApproval as Binder, ReviewBoundHypothesisDetailApprovalError as Error
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def detail():
 d={"schema_version":1,"component_version":"1.17.0","source":"review_bound_fix_hypothesis_approval","review_binding_fingerprint":"a"*64,"planner_fingerprint":"b"*64,"summary_fingerprint":"c"*64,"proposal_fingerprint":"d"*64,"proposal_id":"fix-hypothesis-123","finding_id":"smoke-regression-contract","distinct_result_count":2,"trusted_hypothesis_catalog_fingerprint":"e"*64,"hypothesis_id":"hypothesis:smoke-contract-drift","hypothesis_statement":"Contract drift may explain the recurring failure.","rationale":"Two distinct investigations confirmed the same finding.","validation_questions":["Does the workflow match the declared contract?"],"invalidating_evidence":["The workflow and contract are byte-identical."],"detail_kind":"reviewable_fix_hypothesis_detail","detail_only":True,"required_review":True,"advisory_only":True,"commands":[],"touched_files":[],"patches":[],"write_actions":[],"executable":False,"review_required_before_any_file_scope":True,"review_required_before_any_code_change":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
 d["hypothesis_detail_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
b=Binder(); approved=b.build(detail(),reviewer_id="reviewer:kali",decision="approved",review_note="Permit file-scope proposal preparation only.",component_version="1.18.0")
assert b.verify(approved).ok and approved["approved_for_file_scope_proposal_preparation"] is True
assert approved["commands"]==[] and approved["touched_files"]==[] and approved["patches"]==[] and approved["write_actions"]==[]
rejected=b.build(detail(),reviewer_id="reviewer:kali",decision="rejected",component_version="1.18.0")
assert b.verify(rejected).ok and rejected["approved_for_file_scope_proposal_preparation"] is False
same=b.build(detail(),reviewer_id="reviewer:kali",decision="approved",review_note="Permit file-scope proposal preparation only.",component_version="1.18.0")
assert same["detail_review_fingerprint"]==approved["detail_review_fingerprint"]
bad=detail(); bad["rationale"]="tampered"
try: b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.18.0"); raise AssertionError("tampered detail accepted")
except Error as exc: assert "hypothesis_detail_fingerprint_mismatch" in str(exc)
bad=detail(); bad["touched_files"]=["foo.py"]; bad.pop("hypothesis_detail_fingerprint"); bad["hypothesis_detail_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.18.0"); raise AssertionError("file-scoped detail accepted")
except Error as exc: assert "touched_files_must_be_empty" in str(exc)
bad=detail(); bad["commands"]=["pytest -q"]; bad.pop("hypothesis_detail_fingerprint"); bad["hypothesis_detail_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.18.0"); raise AssertionError("commanded detail accepted")
except Error as exc: assert "commands_must_be_empty" in str(exc)
changed=dict(approved); changed["decision"]="rejected"; assert "detail_review_fingerprint_mismatch" in b.verify(changed).reasons
scope=dict(approved); scope["touched_files"]=["foo.py"]; scope.pop("detail_review_fingerprint"); scope["detail_review_fingerprint"]=hashlib.sha256(c(scope)).hexdigest(); assert "touched_files_must_be_empty" in b.verify(scope).reasons
authority=dict(approved); authority["merge_authority"]=True; authority.pop("detail_review_fingerprint"); authority["detail_review_fingerprint"]=hashlib.sha256(c(authority)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(authority).reasons
claim=dict(approved); claim["claims_modified_code"]=True; claim.pop("detail_review_fingerprint"); claim["detail_review_fingerprint"]=hashlib.sha256(c(claim)).hexdigest(); assert "claims_modified_code_must_be_false" in b.verify(claim).reasons
print(json.dumps({"approved_review_binds_exact_hypothesis_detail":"pass","rejected_review_grants_no_file_scope_permission":"pass","review_binding_is_deterministic":"pass","tampered_hypothesis_detail_rejected":"pass","preexisting_file_scope_rejected":"pass","preexisting_commands_rejected":"pass","binding_tamper_detected":"pass","resealed_file_scope_injection_rejected":"pass","authority_escalation_rejected":"pass","false_code_modification_claim_rejected":"pass"},indent=2))
