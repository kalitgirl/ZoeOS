import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.review_bound_change_plan_approval import (
    ReviewBoundChangePlanApproval as Binder,
    ReviewBoundChangePlanApprovalError as Error,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

FILES=[
    ".github/workflows/zoeos-runtime-validation.yml",
    "tests/test_smoke_regression.py",
]
INTENTS=[
    {
        "path":FILES[0],
        "intent":"Review the workflow contract boundary and describe the smallest compatible validation-path correction.",
    },
    {
        "path":FILES[1],
        "intent":"Review the smoke regression contract and describe the smallest compatibility-preserving test adjustment.",
    },
]

def plan():
    p={
        "schema_version":1,
        "component_version":"1.21.0",
        "source":"review_bound_file_scope_approval",
        "scope_review_fingerprint":"a"*64,
        "file_scope_proposal_fingerprint":"b"*64,
        "detail_review_fingerprint":"c"*64,
        "hypothesis_detail_fingerprint":"d"*64,
        "review_binding_fingerprint":"e"*64,
        "planner_fingerprint":"f"*64,
        "summary_fingerprint":"1"*64,
        "proposal_fingerprint":"2"*64,
        "trusted_scope_catalog_fingerprint":"3"*64,
        "scope_id":"scope:smoke-contract-review",
        "frozen_candidate_files":FILES,
        "required_test_ids":["compile","smoke"],
        "file_intents":INTENTS,
        "plan_kind":"reviewable_bounded_change_plan",
        "plan_only":True,
        "scope_is_frozen":True,
        "required_review":True,
        "advisory_only":True,
        "executable":False,
        "commands":[],
        "patches":[],
        "write_actions":[],
        "claims_files_modified":False,
        "claims_tests_executed":False,
        "review_required_before_any_code_change":True,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    p["change_plan_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p

b=Binder()

approved=b.build(
    plan(),
    reviewer_id="reviewer:kali",
    decision="approved",
    review_note="Permit patch-draft preparation only.",
    component_version="1.22.0",
)
assert b.verify(approved).ok
assert approved["approved_for_patch_draft_preparation"] is True
assert approved["patch_draft_preparation_only"] is True
assert approved["scope_and_test_contract_frozen"] is True
assert approved["approved_candidate_files"]==FILES
assert approved["approved_required_test_ids"]==["compile","smoke"]
assert approved["approved_file_intents"]==INTENTS
assert approved["commands"]==[]
assert approved["patches"]==[]
assert approved["write_actions"]==[]
assert approved["claims_files_modified"] is False

rejected=b.build(
    plan(),
    reviewer_id="reviewer:kali",
    decision="rejected",
    component_version="1.22.0",
)
assert b.verify(rejected).ok
assert rejected["approved_for_patch_draft_preparation"] is False

same=b.build(
    plan(),
    reviewer_id="reviewer:kali",
    decision="approved",
    review_note="Permit patch-draft preparation only.",
    component_version="1.22.0",
)
assert same["change_plan_review_fingerprint"]==approved["change_plan_review_fingerprint"]

bad=plan()
bad["required_test_ids"]=["smoke"]
try:
    b.build(
        bad,
        reviewer_id="reviewer:kali",
        decision="approved",
        component_version="1.22.0",
    )
    raise AssertionError("tampered plan accepted")
except Error as exc:
    assert "change_plan_fingerprint_mismatch" in str(exc)

bad=plan()
bad["executable"]=True
bad.pop("change_plan_fingerprint")
bad["change_plan_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.22.0")
    raise AssertionError("executable plan accepted")
except Error as exc:
    assert "executable_must_be_false" in str(exc)

bad=plan()
bad["commands"]=["pytest -q"]
bad.pop("change_plan_fingerprint")
bad["change_plan_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.22.0")
    raise AssertionError("commanded plan accepted")
except Error as exc:
    assert "commands_must_be_empty" in str(exc)

bad=plan()
bad["frozen_candidate_files"]=["../outside.py",FILES[1]]
bad["file_intents"]=[
    {"path":"../outside.py","intent":"Inspect"},
    INTENTS[1],
]
bad.pop("change_plan_fingerprint")
bad["change_plan_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.22.0")
    raise AssertionError("path escape accepted")
except Error as exc:
    assert str(exc)=="reviewed_change_plan_path_escape"

changed=dict(approved)
changed["approved_required_test_ids"]=["smoke"]
assert "change_plan_review_fingerprint_mismatch" in b.verify(changed).reasons

drift=json.loads(json.dumps(approved))
drift["approved_candidate_files"].append("foo.py")
drift.pop("change_plan_review_fingerprint")
drift["change_plan_review_fingerprint"]=hashlib.sha256(c(drift)).hexdigest()
assert "approved_intents_must_match_frozen_scope" in b.verify(drift).reasons

patched=dict(approved)
patched["patches"]=["@@ fake patch @@"]
patched.pop("change_plan_review_fingerprint")
patched["change_plan_review_fingerprint"]=hashlib.sha256(c(patched)).hexdigest()
assert "patches_must_be_empty" in b.verify(patched).reasons

commanded=dict(approved)
commanded["commands"]=["pytest -q"]
commanded.pop("change_plan_review_fingerprint")
commanded["change_plan_review_fingerprint"]=hashlib.sha256(c(commanded)).hexdigest()
assert "commands_must_be_empty" in b.verify(commanded).reasons

modified=dict(approved)
modified["claims_files_modified"]=True
modified.pop("change_plan_review_fingerprint")
modified["change_plan_review_fingerprint"]=hashlib.sha256(c(modified)).hexdigest()
assert "claims_files_modified_must_be_false" in b.verify(modified).reasons

authority=dict(approved)
authority["merge_authority"]=True
authority.pop("change_plan_review_fingerprint")
authority["change_plan_review_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
    "approved_review_binds_exact_change_plan":"pass",
    "rejected_review_grants_no_patch_draft_permission":"pass",
    "review_binding_is_deterministic":"pass",
    "tampered_source_plan_rejected":"pass",
    "executable_source_plan_rejected":"pass",
    "commanded_source_plan_rejected":"pass",
    "path_escape_rejected":"pass",
    "binding_tamper_and_scope_drift_detected":"pass",
    "patch_or_command_injection_rejected":"pass",
    "false_mutation_or_authority_escalation_rejected":"pass"
},indent=2))
