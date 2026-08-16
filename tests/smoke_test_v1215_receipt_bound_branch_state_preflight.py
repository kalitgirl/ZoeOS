import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.receipt_bound_branch_state_preflight import (
    ReceiptBoundBranchStatePreflight,
    ReceiptBoundBranchStatePreflightError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

BASE="ff45f00437a9e195ac2d8e59719a5196127b11a3"
BRANCH="agent/cognitive-v1-21-4-repository-action-receipt"

def receipt():
    identity={
        "preparation_fingerprint":"a"*64,
        "branch_name":BRANCH,
        "base_sha":BASE,
        "head_sha":BASE,
        "action":"create_branch",
    }
    r={
        "schema_version":1,
        "component_version":"1.21.4",
        "source":"safe_next_step_preparation",
        "next_step_preparation_fingerprint":"a"*64,
        "baseline_selection_fingerprint":"b"*64,
        "selected_parent_sha":BASE,
        "branch_name":BRANCH,
        "base_sha":BASE,
        "head_sha":BASE,
        "action":"create_branch",
        "success":True,
        "branch_creation_observed":True,
        "branch_head_matches_prepared_base":True,
        "files_modified":False,
        "commits_created":False,
        "receipt_is_evidence_only":True,
        "dedupe_key":hashlib.sha256(c(identity)).hexdigest(),
        "execution_authority":False,
        "file_modification_authority":False,
        "branch_creation_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
        "claims_files_modified":False,
        "claims_commits_created":False,
    }
    r["repository_action_receipt_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
    return r

def observation(head=BASE, branch=BRANCH):
    return {
        "branch_name":branch,
        "head_sha":head,
        "observation_only":True,
        "commands_executed_by_component":False,
        "files_modified_by_component":False,
        "repository_writes_by_component":False,
    }

b=ReceiptBoundBranchStatePreflight()

p=b.build(receipt(),observation(),component_version="1.21.5")
assert b.verify(p).ok
assert p["branch_head_unchanged_since_creation"] is True
assert p["branch_state_clean_for_separate_write_review"] is True
assert p["expected_head_sha"]==BASE
assert p["observed_head_sha"]==BASE
assert p["repository_writes_by_component"] is False
assert p["branch_update_authority"] is False

p2=b.build(receipt(),observation(),component_version="1.21.5")
assert p2["dedupe_key"]==p["dedupe_key"]
assert p2["branch_state_preflight_fingerprint"]==p["branch_state_preflight_fingerprint"]

try:
    b.build(receipt(),observation(head="9"*40),component_version="1.21.5")
    raise AssertionError("branch drift accepted")
except ReceiptBoundBranchStatePreflightError as exc:
    assert "observed_branch_head_drift" in str(exc)

try:
    b.build(receipt(),observation(branch="agent/other"),component_version="1.21.5")
    raise AssertionError("wrong branch accepted")
except ReceiptBoundBranchStatePreflightError as exc:
    assert "observed_branch_name_mismatch" in str(exc)

bad=receipt()
bad["head_sha"]="8"*40
try:
    b.build(bad,observation(),component_version="1.21.5")
    raise AssertionError("tampered receipt accepted")
except ReceiptBoundBranchStatePreflightError as exc:
    assert "repository_action_receipt_fingerprint_mismatch" in str(exc)

bad_obs=observation()
bad_obs["repository_writes_by_component"]=True
try:
    b.build(receipt(),bad_obs,component_version="1.21.5")
    raise AssertionError("write observation accepted")
except ReceiptBoundBranchStatePreflightError as exc:
    assert "repository_writes_by_component_must_be_false" in str(exc)

changed=dict(p)
changed["observed_head_sha"]="7"*40
assert "branch_state_preflight_fingerprint_mismatch" in b.verify(changed).reasons

drift=dict(p)
drift["observed_head_sha"]="6"*40
drift["branch_head_unchanged_since_creation"]=True
drift["branch_state_clean_for_separate_write_review"]=True
identity={
    "repository_action_receipt_fingerprint":drift["repository_action_receipt_fingerprint"],
    "branch_name":drift["branch_name"],
    "head_sha":drift["observed_head_sha"],
}
drift["dedupe_key"]=hashlib.sha256(c(identity)).hexdigest()
drift.pop("branch_state_preflight_fingerprint")
drift["branch_state_preflight_fingerprint"]=hashlib.sha256(c(drift)).hexdigest()
assert "observed_branch_head_drift" in b.verify(drift).reasons

authority=dict(p)
authority["branch_update_authority"]=True
authority.pop("branch_state_preflight_fingerprint")
authority["branch_state_preflight_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "branch_update_authority_must_be_false" in b.verify(authority).reasons

claim=dict(p)
claim["claims_branch_moved"]=True
claim.pop("branch_state_preflight_fingerprint")
claim["branch_state_preflight_fingerprint"]=hashlib.sha256(c(claim)).hexdigest()
assert "claims_branch_moved_must_be_false" in b.verify(claim).reasons

print(json.dumps({
    "exact_receipted_branch_state_passes":"pass",
    "preflight_is_deterministic":"pass",
    "branch_head_drift_rejected":"pass",
    "wrong_branch_name_rejected":"pass",
    "tampered_receipt_rejected":"pass",
    "component_side_repository_write_claim_rejected":"pass",
    "preflight_tamper_detected":"pass",
    "false_clean_state_on_drift_rejected":"pass",
    "branch_update_authority_escalation_rejected":"pass",
    "false_branch_moved_claim_rejected":"pass"
},indent=2))
