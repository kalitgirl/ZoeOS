import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.review_bound_ci_hardening_approval import ReviewBoundCIHardeningApproval as B,ReviewBoundCIHardeningApprovalError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def planner():
 p={"proposal_id":"ci-hardening-1234567890abcdef","proposal_kind":"review_ci_hardening_for_recurring_failure","source":"bounded_v109_ci_learning_summary","summary_fingerprint":"a"*64,"lesson_key":"ci_failure:Run ZoeOS regression smoke tests","failed_step":"Run ZoeOS regression smoke tests","distinct_run_count":2,"head_shas":["1"*40,"2"*40],"recommended_review_action":"inspect recurring CI failure and prepare a bounded fix proposal","required_review":True,"advisory_only":True,"executable":False,"commands":[],"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
 r={"schema_version":1,"component_version":"1.10.0","summary_fingerprint":"a"*64,"max_proposals":5,"candidate_count":1,"proposal_count":1,"proposals":[p],"successful_ci_lessons_ignored":True,"replay_recurrence_inherited_as_false":True,"required_review":True,"advisory_only":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; r["planner_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
b=B(); p=planner(); a=b.build(p,proposal_id="ci-hardening-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.11.0"); assert b.verify(a).ok and a["approved_for_investigation_plan_preparation"] is True
r=b.build(p,proposal_id="ci-hardening-1234567890abcdef",reviewer_id="reviewer:kali",decision="rejected",component_version="1.11.0"); assert b.verify(r).ok and r["approved_for_investigation_plan_preparation"] is False
a2=b.build(planner(),proposal_id="ci-hardening-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.11.0"); assert a2["review_binding_fingerprint"]==a["review_binding_fingerprint"]
for mut,needle in [(lambda x:x.update({"proposal_count":9}),"planner_fingerprint_mismatch"),(lambda x:x["proposals"][0].update({"executable":True}),"proposal_must_be_non_executable"),(lambda x:x["proposals"][0].update({"commands":["pytest -q"]}),"proposal_commands_must_be_empty")]:
 bad=planner(); mut(bad); bad.pop("planner_fingerprint",None); bad["planner_fingerprint"]=hashlib.sha256(c(bad)).hexdigest() if needle!="planner_fingerprint_mismatch" else planner()["planner_fingerprint"]
 try: b.build(bad,proposal_id="ci-hardening-1234567890abcdef",reviewer_id="reviewer:kali",decision="approved",component_version="1.11.0"); raise AssertionError("accepted")
 except E as e: assert needle in str(e)
try: b.build(p,proposal_id="missing",reviewer_id="reviewer:kali",decision="approved",component_version="1.11.0"); raise AssertionError("accepted")
except E as e: assert "proposal_must_exist_exactly_once" in str(e)
changed=dict(a); changed["decision"]="rejected"; assert "review_binding_fingerprint_mismatch" in b.verify(changed).reasons
claim=dict(a); claim["claims_modified_code"]=True; claim.pop("review_binding_fingerprint"); claim["review_binding_fingerprint"]=hashlib.sha256(c(claim)).hexdigest(); assert "claims_modified_code_must_be_false" in b.verify(claim).reasons
auth=dict(a); auth["merge_authority"]=True; auth.pop("review_binding_fingerprint"); auth["review_binding_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"approved_review_binds_exact_ci_hardening_proposal":"pass","rejected_review_grants_no_investigation_permission":"pass","review_binding_is_deterministic":"pass","missing_proposal_rejected":"pass","tampered_planner_rejected":"pass","executable_proposal_rejected":"pass","commanded_proposal_rejected":"pass","binding_tamper_detected":"pass","false_code_modification_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
