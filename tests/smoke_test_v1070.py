import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.review_bound_regression_draft_preflight import (
    ReviewBoundRegressionDraftPreflight as Binder,
    ReviewBoundRegressionDraftPreflightError as Error,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def draft():
    r={
        "schema_version":1,
        "component_version":"1.06.0",
        "source":"review_bound_recurring_lesson_approval",
        "approval_fingerprint":"a"*64,
        "planner_fingerprint":"b"*64,
        "summary_fingerprint":"c"*64,
        "proposal_id":"regression-1234567890abcdef",
        "proposal_fingerprint":"d"*64,
        "lesson_key":"validated_self_change_failed:smoke",
        "distinct_event_count":3,
        "focus_test_ids":["smoke"],
        "trusted_scope_catalog_fingerprint":"e"*64,
        "trusted_scope_ids":["scope:smoke-regression"],
        "touched_files":["tests/test_smoke_regression.py"],
        "required_test_ids":["compile","smoke"],
        "draft_kind":"reviewable_regression_recipe",
        "draft_only":True,
        "required_review":True,
        "advisory_only":True,
        "executable":False,
        "commands":[],
        "arbitrary_paths_allowed":False,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
        "claims_modified_code":False,
        "claims_executed":False,
        "claims_staged":False,
        "claims_pushed":False,
        "claims_merged":False,
        "claims_promoted":False,
    }
    r["draft_recipe_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
    return r

b=Binder()
d=draft()

approved=b.build(
    d,
    reviewer_id="reviewer:kali",
    decision="approved",
    review_note="Permit preflight preparation only.",
    component_version="1.07.0",
)
assert b.verify(approved).ok
assert approved["approved_for_preflight_preparation"] is True
assert approved["preflight_preparation_only"] is True
assert approved["draft_recipe_fingerprint"]==d["draft_recipe_fingerprint"]
assert approved["execution_authority"] is False

rejected=b.build(
    d,
    reviewer_id="reviewer:kali",
    decision="rejected",
    component_version="1.07.0",
)
assert b.verify(rejected).ok
assert rejected["approved_for_preflight_preparation"] is False

approved2=b.build(
    draft(),
    reviewer_id="reviewer:kali",
    decision="approved",
    review_note="Permit preflight preparation only.",
    component_version="1.07.0",
)
assert approved["preflight_review_fingerprint"]==approved2["preflight_review_fingerprint"]

bad=draft()
bad["required_test_ids"]=["smoke"]
try:
    b.build(
        bad,
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.07.0",
    )
    raise AssertionError("tampered draft accepted")
except Error as exc:
    assert "draft_recipe_fingerprint_mismatch" in str(exc)

bad=draft()
bad["executable"]=True
bad.pop("draft_recipe_fingerprint")
bad["draft_recipe_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(
        bad,
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.07.0",
    )
    raise AssertionError("executable draft accepted")
except Error as exc:
    assert "executable_must_be_false" in str(exc) or "draft_must_be_non_executable" in str(exc)

bad=draft()
bad["commands"]=["pytest -q"]
bad.pop("draft_recipe_fingerprint")
bad["draft_recipe_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(
        bad,
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.07.0",
    )
    raise AssertionError("command-bearing draft accepted")
except Error as exc:
    assert "commands_must_be_empty" in str(exc) or "draft_commands_must_be_empty" in str(exc)

changed=dict(approved)
changed["required_test_ids"]=["smoke"]
assert "preflight_review_fingerprint_mismatch" in b.verify(changed).reasons

claim=dict(approved)
claim["claims_modified_code"]=True
claim.pop("preflight_review_fingerprint")
claim["preflight_review_fingerprint"]=hashlib.sha256(c(claim)).hexdigest()
assert "claims_modified_code_must_be_false" in b.verify(claim).reasons

authority=dict(approved)
authority["merge_authority"]=True
authority.pop("preflight_review_fingerprint")
authority["preflight_review_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
    "approved_exact_draft_gets_preflight_permission":"pass",
    "rejected_draft_gets_no_preflight_permission":"pass",
    "review_binding_is_deterministic":"pass",
    "exact_draft_fingerprint_preserved":"pass",
    "tampered_draft_rejected":"pass",
    "executable_draft_rejected":"pass",
    "command_bearing_draft_rejected":"pass",
    "binding_tamper_detected":"pass",
    "false_code_modification_claim_rejected":"pass",
    "authority_escalation_rejected":"pass"
},indent=2))
