import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.candidate_validation_outcome_router import CandidateValidationOutcomeRouter,CandidateValidationOutcomeRouterError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="3cd521b0fcb5fc2e3ae2ac0d79bd55f331f0a82c"
FAILED="e29ea96ed9d22c04a91684de4e027c56c1be6404"
BRANCH="agent/cognitive-v1-21-5-5-2-verified-candidate-admission"
b=CandidateValidationOutcomeRouter()
real=b.build(verified_parent_sha=PARENT,candidate_sha=FAILED,candidate_branch=BRANCH,
 validation_status="completed",validation_conclusion="failure",validation_run=31966757224,
 validation_number=185,failed_step="Run ZoeOS regression smoke tests",component_version="1.21.5.5.3")
assert b.verify(real).ok and real["route"]=="quarantine_candidate" and real["candidate_is_quarantined"] is True
hold=b.build(verified_parent_sha=PARENT,candidate_sha="9"*40,candidate_branch="agent/future",
 validation_status="in_progress",component_version="1.21.5.5.3")
assert b.verify(hold).ok and hold["route"]=="hold_candidate"
admit=b.build(verified_parent_sha=PARENT,candidate_sha="8"*40,candidate_branch="agent/future-ok",
 validation_status="completed",validation_conclusion="success",validation_run=40000000001,
 validation_number=186,component_version="1.21.5.5.3")
assert b.verify(admit).ok and admit["route"]=="admit_candidate"
real2=b.build(verified_parent_sha=PARENT,candidate_sha=FAILED,candidate_branch=BRANCH,
 validation_status="completed",validation_conclusion="failure",validation_run=31966757224,
 validation_number=185,failed_step="Run ZoeOS regression smoke tests",component_version="1.21.5.5.3")
assert real2["outcome_router_fingerprint"]==real["outcome_router_fingerprint"]
try:
 b.build(verified_parent_sha=PARENT,candidate_sha="7"*40,candidate_branch="x",
  validation_status="in_progress",validation_conclusion="success",component_version="1.21.5.5.3")
 raise AssertionError
except CandidateValidationOutcomeRouterError as e:
 assert "incomplete_validation_must_not_have_conclusion" in str(e)
try:
 b.build(verified_parent_sha=PARENT,candidate_sha="6"*40,candidate_branch="x",
  validation_status="completed",validation_conclusion="failure",validation_run=1,validation_number=1,
  component_version="1.21.5.5.3")
 raise AssertionError
except CandidateValidationOutcomeRouterError as e:
 assert "failed_step_required_for_non_success" in str(e)
changed=dict(real); changed["route"]="admit_candidate"
assert "outcome_router_fingerprint_mismatch" in b.verify(changed).reasons
false=dict(real); false["candidate_is_verified_stable"]=True
false.pop("outcome_router_fingerprint"); false["outcome_router_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "verified_stable_false_claim" in b.verify(false).reasons
authority=dict(real); authority["promotion_authority"]=True
authority.pop("outcome_router_fingerprint"); authority["outcome_router_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({"real_failed_v121552_routes_to_quarantine":"pass","in_progress_routes_to_hold":"pass",
"completed_success_routes_to_admission":"pass","routing_is_deterministic":"pass",
"incomplete_success_claim_rejected":"pass","failed_result_requires_failed_step":"pass",
"route_tamper_detected":"pass","false_stability_claim_rejected":"pass",
"promotion_authority_escalation_rejected":"pass"},indent=2))
