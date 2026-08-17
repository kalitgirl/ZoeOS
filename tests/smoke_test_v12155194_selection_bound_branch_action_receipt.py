import hashlib,json,sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.selection_bound_branch_action_receipt import (
    SelectionBoundBranchActionReceipt,
    SelectionBoundBranchActionReceiptError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

PARENT="370fd78b0eaf154f4dea44fc65e7af806bcbfe8d"
SKIPPED=["56f99a0f8f925c1edf2b0886ad4db87bb99003e7",
         "827b846b6f35d2ddaa60501577efe04d9400c113"]
BRANCH="agent/cognitive-v1-21-5-5-19-4-selection-bound-branch-action-receipt"

def prep():
    p={
        "schema_version":1,
        "component_version":"1.21.5.5.19.3",
        "source":"stable_parent_fallback_selector",
        "stable_parent_selection_fingerprint":"a"*64,
        "selected_parent_sha":PARENT,
        "selected_validation_run":32044410405,
        "selected_validation_number":206,
        "skipped_candidate_shas":SKIPPED,
        "step_id":"cognitive-v1.21.5.5.19.4-selection-bound-branch-action-receipt",
        "step_summary":"Seal evidence that a real branch starts from the exact selected verified parent.",
        "expected_artifact_version":"1.21.5.5.19.4",
        "suggested_branch_name":BRANCH,
        "branch_base_sha":PARENT,
        "branch_base_must_equal_selected_parent":True,
        "skipped_candidates_are_parent_ineligible":True,
        "selection_revalidation_required":True,
        "preparation_only":True,
        "branch_created":False,
        "files_modified":False,
        "repository_action_performed":False,
        "execution_authority":False,
        "branch_creation_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    p["selection_bound_next_step_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p

def obs(branch=BRANCH,base=PARENT,head=PARENT):
    return {
        "branch_name":branch,
        "base_sha":base,
        "initial_head_sha":head,
        "action":"create_branch",
        "success":True,
        "files_modified":False,
        "commits_created":False,
    }

b=SelectionBoundBranchActionReceipt()
r=b.build(prep(),obs(),component_version="1.21.5.5.19.4")
assert b.verify(r).ok
assert r["branch_started_at_selected_verified_parent"] is True
assert r["base_sha"]==PARENT
assert r["initial_head_sha"]==PARENT

r2=b.build(prep(),obs(),component_version="1.21.5.5.19.4")
assert r2["branch_action_receipt_fingerprint"]==r["branch_action_receipt_fingerprint"]

try:
    b.build(prep(),obs(branch="agent/wrong"),component_version="1.21.5.5.19.4")
    raise AssertionError
except SelectionBoundBranchActionReceiptError as e:
    assert "observed_branch_name_mismatch" in str(e)

try:
    b.build(prep(),obs(base=SKIPPED[0],head=SKIPPED[0]),component_version="1.21.5.5.19.4")
    raise AssertionError
except SelectionBoundBranchActionReceiptError as e:
    assert "observed_base_sha_mismatch" in str(e)
    assert "skipped_candidate_cannot_be_observed_base" in str(e)

try:
    b.build(prep(),obs(head="9"*40),component_version="1.21.5.5.19.4")
    raise AssertionError
except SelectionBoundBranchActionReceiptError as e:
    assert "initial_head_must_equal_base_sha" in str(e)

bad=prep(); bad["selected_parent_sha"]="8"*40
try:
    b.build(bad,obs(),component_version="1.21.5.5.19.4")
    raise AssertionError
except SelectionBoundBranchActionReceiptError as e:
    assert "selection_bound_next_step_fingerprint_mismatch" in str(e)

bad_obs=obs(); bad_obs["files_modified"]=True
try:
    b.build(prep(),bad_obs,component_version="1.21.5.5.19.4")
    raise AssertionError
except SelectionBoundBranchActionReceiptError as e:
    assert "branch_creation_observation_must_not_claim_file_modification" in str(e)

changed=dict(r); changed["base_sha"]="7"*40
assert "branch_action_receipt_fingerprint_mismatch" in b.verify(changed).reasons

false_base=dict(r); false_base["base_sha"]=SKIPPED[0]
false_base["initial_head_sha"]=SKIPPED[0]
false_base.pop("branch_action_receipt_fingerprint")
false_base["branch_action_receipt_fingerprint"]=hashlib.sha256(c(false_base)).hexdigest()
assert "base_must_equal_selected_parent" in b.verify(false_base).reasons
assert "skipped_candidate_cannot_be_base" in b.verify(false_base).reasons

false_write=dict(r); false_write["files_modified"]=True
false_write.pop("branch_action_receipt_fingerprint")
false_write["branch_action_receipt_fingerprint"]=hashlib.sha256(c(false_write)).hexdigest()
assert "files_modified_must_be_false" in b.verify(false_write).reasons

authority=dict(r); authority["promotion_authority"]=True
authority.pop("branch_action_receipt_fingerprint")
authority["branch_action_receipt_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
    "exact_selected_parent_branch_creation_receipted":"pass",
    "receipt_is_deterministic":"pass",
    "wrong_branch_name_rejected":"pass",
    "skipped_candidate_base_rejected":"pass",
    "moved_initial_head_rejected":"pass",
    "tampered_preparation_rejected":"pass",
    "false_file_write_observation_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "resealed_skipped_base_rejected":"pass",
    "authority_escalation_rejected":"pass"
},indent=2))
