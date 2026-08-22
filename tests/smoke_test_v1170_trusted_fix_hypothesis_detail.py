import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.trusted_fix_hypothesis_detail import TrustedFixHypothesisDetail as B,TrustedFixHypothesisDetailError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def binding(decision="approved"):
 b={"schema_version":1,"component_version":"1.16.0","planner_fingerprint":"a"*64,"summary_fingerprint":"b"*64,"proposal_id":"fix-hypothesis-1","proposal_fingerprint":"c"*64,"finding_id":"smoke-regression-contract","distinct_result_count":2,"reviewer_id":"reviewer:kali","decision":decision,"approved_for_hypothesis_detail_preparation":decision=="approved","hypothesis_detail_preparation_only":True,"review_required_before_any_file_scope":True,"review_required_before_any_code_change":True,"advisory_only":True,"commands":[],"touched_files":[],"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}; b["review_binding_fingerprint"]=hashlib.sha256(c(b)).hexdigest(); return b
def catalog():
 x={"schema_version":1,"commands_allowed":False,"file_scope_allowed":False,"write_actions_allowed":False,"patches_allowed":False,"entries":{"smoke-regression-contract":{"hypothesis_id":"hypothesis:smoke-contract-drift","hypothesis_statement":"Recurring smoke failure may reflect contract drift.","rationale":"Distinct investigations confirmed the same finding.","validation_questions":["Does runtime invoke the declared smoke contract?"],"invalidating_evidence":["Workflow and declared contract are equivalent."],"commands":[],"touched_files":[],"patches":[],"write_actions":[]}}}; x["catalog_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
b=B(); d=b.build(binding(),catalog(),component_version="1.17.0"); assert b.verify(d).ok; assert d["commands"]==d["touched_files"]==d["patches"]==d["write_actions"]==[]; assert d["executable"] is False
d2=b.build(binding(),catalog(),component_version="1.17.0"); assert d2["hypothesis_detail_fingerprint"]==d["hypothesis_detail_fingerprint"]
for make,needle in [(lambda:(binding("rejected"),catalog()),"review_decision_must_be_approved"),(lambda:(dict(binding(),finding_id="unknown"),catalog()),"review_binding_fingerprint_mismatch")]:
 try:
  bb,cc=make(); b.build(bb,cc,component_version="1.17.0"); raise AssertionError('accepted')
 except E as e: assert needle in str(e)
bad=catalog(); bad["commands_allowed"]=True
try: b.build(binding(),bad,component_version="1.17.0"); raise AssertionError('tampered catalog')
except E as e: assert "catalog_fingerprint_mismatch" in str(e)
bad=catalog(); bad["commands_allowed"]=True; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(binding(),bad,component_version="1.17.0"); raise AssertionError('command catalog')
except E as e: assert "commands_allowed_must_be_false" in str(e)
bad=catalog(); bad["entries"]["smoke-regression-contract"]["touched_files"]=["foo.py"]; bad.pop("catalog_fingerprint"); bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(binding(),bad,component_version="1.17.0"); raise AssertionError('file scope')
except E as e: assert "trusted_entry_touched_files_must_be_empty" in str(e)
changed=dict(d); changed["rationale"]="different"; assert "hypothesis_detail_fingerprint_mismatch" in b.verify(changed).reasons
x=dict(d); x["executable"]=True; x.pop("hypothesis_detail_fingerprint"); x["hypothesis_detail_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "executable_must_be_false" in b.verify(x).reasons
x=dict(d); x["touched_files"]=["foo.py"]; x.pop("hypothesis_detail_fingerprint"); x["hypothesis_detail_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "touched_files_must_be_empty" in b.verify(x).reasons
x=dict(d); x["merge_authority"]=True; x.pop("hypothesis_detail_fingerprint"); x["hypothesis_detail_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(x).reasons
print(json.dumps({"approved_review_creates_trusted_hypothesis_detail":"pass","detail_is_deterministic":"pass","rejected_review_rejected":"pass","binding_tamper_rejected":"pass","tampered_catalog_rejected":"pass","command_enabled_catalog_rejected":"pass","entry_file_scope_injection_rejected":"pass","detail_tamper_detected":"pass","executable_or_file_scope_escalation_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
