import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.review_bound_recurring_lesson_approval import (
    ReviewBoundRecurringLessonApproval as Approval,
    ReviewBoundRecurringLessonApprovalError as Error,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def planner():
    proposal = {
        "proposal_id":"regression-1234567890abcdef",
        "proposal_kind":
            "review_regression_for_recurring_validation_failure",
        "source":"bounded_v103_recurring_lesson_summary",
        "summary_fingerprint":"a"*64,
        "lesson_key":"validated_self_change_failed:smoke",
        "distinct_event_count":3,
        "focus_test_ids":["smoke"],
        "score":80,
        "required_review":True,
        "advisory_only":True,
        "executable":False,
    }
    result = {
        "schema_version":1,
        "component_version":"1.04.0",
        "summary_fingerprint":"a"*64,
        "minimum_recurrence":2,
        "max_proposals":5,
        "candidate_count":1,
        "proposal_count":1,
        "proposals":[proposal],
        "ignored_success_lessons":True,
        "replay_recurrence_inherited_as_false":True,
        "required_review":True,
        "advisory_only":True,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    result["planner_fingerprint"]=hashlib.sha256(c(result)).hexdigest()
    return result

b=Approval()
p=planner()

approved=b.build(
    p,
    proposal_id="regression-1234567890abcdef",
    reviewer_id="reviewer:kali",
    decision="approved",
    review_note="Prepare a regression recipe for review only.",
    component_version="1.05.0",
)
assert b.verify(approved).ok
assert approved["approved_for_regression_recipe_preparation"] is True
assert approved["regression_recipe_preparation_only"] is True
assert approved["execution_authority"] is False

rejected=b.build(
    p,
    proposal_id="regression-1234567890abcdef",
    reviewer_id="reviewer:kali",
    decision="rejected",
    component_version="1.05.0",
)
assert b.verify(rejected).ok
assert rejected["approved_for_regression_recipe_preparation"] is False

approved2=b.build(
    planner(),
    proposal_id="regression-1234567890abcdef",
    reviewer_id="reviewer:kali",
    decision="approved",
    review_note="Prepare a regression recipe for review only.",
    component_version="1.05.0",
)
assert approved["approval_fingerprint"]==approved2["approval_fingerprint"]

try:
    b.build(
        p,
        proposal_id="missing",
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.05.0",
    )
    raise AssertionError("missing proposal accepted")
except Error as exc:
    assert "proposal_must_exist_exactly_once" in str(exc)

bad=planner()
bad["proposal_count"]=99
try:
    b.build(
        bad,
        proposal_id="regression-1234567890abcdef",
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.05.0",
    )
    raise AssertionError("tampered planner accepted")
except Error as exc:
    assert "planner_fingerprint_mismatch" in str(exc)

bad=planner()
bad["proposals"][0]["executable"]=True
bad.pop("planner_fingerprint")
bad["planner_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(
        bad,
        proposal_id="regression-1234567890abcdef",
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.05.0",
    )
    raise AssertionError("executable proposal accepted")
except Error as exc:
    assert "proposal_executable_must_be_false" in str(exc)

changed=dict(approved)
changed["decision"]="rejected"
assert "approval_fingerprint_mismatch" in b.verify(changed).reasons

authority=dict(approved)
authority["merge_authority"]=True
authority.pop("approval_fingerprint")
authority["approval_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(authority).reasons

claim=dict(approved)
claim["claims_promoted"]=True
claim.pop("approval_fingerprint")
claim["approval_fingerprint"]=hashlib.sha256(c(claim)).hexdigest()
assert "claims_promoted_must_be_false" in b.verify(claim).reasons

print(json.dumps({
    "approved_review_binds_exact_proposal":"pass",
    "rejected_review_records_no_recipe_permission":"pass",
    "review_binding_is_deterministic":"pass",
    "unknown_proposal_rejected":"pass",
    "tampered_planner_rejected":"pass",
    "executable_proposal_rejected":"pass",
    "approval_tamper_detected":"pass",
    "authority_escalation_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
