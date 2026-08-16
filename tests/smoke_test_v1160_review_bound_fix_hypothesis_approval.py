import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.review_bound_fix_hypothesis_approval import ReviewBoundFixHypothesisApproval as B,ReviewBoundFixHypothesisApprovalError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def planner():
 p={"proposal_id":"fix-hypothesis-1234567890abcdef","proposal_kind":"review_fix_hypothesis_for_recurring_confirmed_investigation_finding","source":"bounded_v114_investigation_learning_summary","summary_fingerprint":"a"*64,"finding_id":"smoke-regression-contract","distinct_result_count":2,"investigation_ids":["ci-investigation:regression-smoke"],"plan_fingerprints":["1"*64,"2"*64],"latest_evidence":"Two distinct investigations confirmed the same contract failure.","recommended_review_action":"prepare a bounded fix hypothesis for review","required_review":True,"advisory_only":True,"executable":False,"commands":[],"touched_files":[],"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
 r={"schema_version":1,"component_version":"1.15.0","summary_fingerprint":"a"*64,"recurrence_threshold":2,"max_proposals":5,"candidate_count":1,"proposal_count":1,"proposals":[p],"nonconfirmed_findings_ignored":True,"replay_recurrence_inherited_as_false":True,"required_review":True,"advisory_only":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
 r["planner_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
b=B(); p=planner()
a=b.build(p,proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",review_note="Permit hypothesis detail preparation only.",component_version="1.16.0")
assert b.verify(a).ok and a["approved_for_hypothesis_detail_preparation"] is True and a["commands"]==[] and a["touched_files"]==[]
r=b.build(p,proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="rejected",component_version="1.16.0")
assert b.verify(r).ok and r["approved_for_hypothesis_detail_preparation"] is False
a2=b.build(planner(),proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",review_note="Permit hypothesis detail preparation only.",component_version="1.16.0")
assert a2["review_binding_fingerprint"]==a["review_binding_fingerprint"]
try: b.build(p,proposal_id="missing",reviewer_id="reviewer:kali",decision="approved",component_version="1.16.0"); raise AssertionError()
except E as e: assert "proposal_must_exist_exactly_once" in str(e)
bad=planner(); bad["proposal_count"]=9
try: b.build(bad,proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.16.0"); raise AssertionError()
except E as e: assert "planner_fingerprint_mismatch" in str(e)
bad=planner(); bad["proposals"][0]["executable"]=True; bad.pop("planner_fingerprint"); bad["planner_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bad,proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.16.0"); raise AssertionError()
except E as e: assert "proposal_must_be_non_executable" in str(e)
bad=planner(); bad["proposals"][0]["touched_files"]=["foo.py"]; bad.pop("planner_fingerprint"); bad["planner_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bad,proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.16.0"); raise AssertionError()
except E as e: assert "proposal_touched_files_must_be_empty" in str(e)
bad=planner(); bad["proposals"][0]["commands"]=["pytest -q"]; bad.pop("planner_fingerprint"); bad["planner_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bad,proposal_id="fix-hypothesis-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.16.0"); raise AssertionError()
except E as e: assert "proposal_commands_must_be_empty" in str(e)
changed=dict(a); changed["decision"]="rejected"; assert "review_binding_fingerprint_mismatch" in b.verify(changed).reasons
files=dict(a); files["touched_files"]=["foo.py"]; files.pop("review_binding_fingerprint"); files["review_binding_fingerprint"]=hashlib.sha256(c(files)).hexdigest(); assert "touched_files_must_be_empty" in b.verify(files).reasons
auth=dict(a); auth["merge_authority"]=True; auth.pop("review_binding_fingerprint"); auth["review_binding_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"approved_review_binds_exact_fix_hypothesis":"pass","rejected_review_grants_no_hypothesis_permission":"pass","review_binding_is_deterministic":"pass","unknown_proposal_rejected":"pass","tampered_planner_rejected":"pass","executable_proposal_rejected":"pass","file_scope_injection_rejected":"pass","command_injection_rejected":"pass","binding_tamper_detected":"pass","authority_escalation_rejected":"pass"},indent=2))
