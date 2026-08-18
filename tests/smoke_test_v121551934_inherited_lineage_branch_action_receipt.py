import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.inherited_lineage_branch_action_receipt import (
    InheritedLineageBranchActionReceipt,
    InheritedLineageBranchActionReceiptError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

PARENT="ebfbcbc41d0ee0a35b30c43a9303baa6720bbc1d"
BRANCH="agent/cognitive-v1-21-5-5-19-34-inherited-lineage-branch-action-receipt"

def prep(source="verified_merge_commit", inherited="verified_merge_commit"):
    inherited_present=inherited is not None
    p={
        "schema_version":1,
        "component_version":"1.21.5.5.19.33",
        "record_kind":"inherited_lineage_selection_bound_next_step",
        "stable_parent_selection_fingerprint":"a"*64,
        "selected_parent_sha":PARENT,
        "selected_validation_number":237,
        "selected_validation_run":32191049639,
        "selected_source_kind":source,
        "selected_source_rank":1 if source=="verified_merge_commit" else 0,
        "selected_has_inherited_lineage":inherited_present,
        "selected_inherited_source_kind":inherited,
        "selected_inherited_source_rank":(
            None if inherited is None
            else (1 if inherited=="verified_merge_commit" else 0)
        ),
        "selected_inherited_source_identity_preserved":(
            None if inherited is None else True
        ),
        "current_and_inherited_provenance_preserved":True,
        "inherited_lineage_is_integrity_only_not_branch_base_input":True,
        "ranking_rule":"validation_number_then_run_then_verified_merge_lineage_then_sha",
        "step_id":"cognitive-v1.21.5.5.19.34-inherited-lineage-branch-action-receipt",
        "step_summary":"Preserve current and inherited provenance across the real branch creation boundary.",
        "expected_artifact_version":"1.21.5.5.19.34",
        "suggested_branch_name":BRANCH,
        "branch_base_sha":PARENT,
        "branch_base_must_equal_selected_parent":True,
        "selection_revalidation_required":True,
        "current_source_identity_must_be_preserved":True,
        "inherited_source_identity_must_be_preserved_when_present":True,
        "preparation_only":True,
        "branch_created":False,
        "files_modified":False,
        "repository_action_performed":False,
        "push_performed":False,
        "merge_performed":False,
        "promotion_performed":False,
    }
    p["inherited_lineage_next_step_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p

def obs(source="verified_merge_commit", inherited="verified_merge_commit"):
    inherited_present=inherited is not None
    return {
        "branch_name":BRANCH,
        "base_sha":PARENT,
        "initial_head_sha":PARENT,
        "selected_source_kind":source,
        "selected_source_rank":1 if source=="verified_merge_commit" else 0,
        "selected_has_inherited_lineage":inherited_present,
        "selected_inherited_source_kind":inherited,
        "selected_inherited_source_rank":(
            None if inherited is None
            else (1 if inherited=="verified_merge_commit" else 0)
        ),
        "selected_inherited_source_identity_preserved":(
            None if inherited is None else True
        ),
        "action":"create_branch",
        "success":True,
        "files_modified":False,
        "commits_created":False,
    }

g=InheritedLineageBranchActionReceipt()

r=g.build(prep(),obs(),component_version="1.21.5.5.19.34")
assert g.verify(r).ok
assert r["base_sha"]==PARENT
assert r["selected_source_kind"]=="verified_merge_commit"
assert r["selected_inherited_source_kind"]=="verified_merge_commit"
assert r["inherited_source_identity_preserved_through_branch"] is True

candidate=g.build(
    prep("verified_candidate",None),
    obs("verified_candidate",None),
    component_version="1.21.5.5.19.34",
)
assert g.verify(candidate).ok
assert candidate["selected_has_inherited_lineage"] is False

inherited_candidate=g.build(
    prep("verified_merge_commit","verified_candidate"),
    obs("verified_merge_commit","verified_candidate"),
    component_version="1.21.5.5.19.34",
)
assert g.verify(inherited_candidate).ok

r2=g.build(prep(),obs(),component_version="1.21.5.5.19.34")
assert r2["branch_action_receipt_fingerprint"]==r["branch_action_receipt_fingerprint"]

bad=obs()
bad["selected_source_rank"]=0
try:
    g.build(prep(),bad,component_version="1.21.5.5.19.34")
    raise AssertionError
except InheritedLineageBranchActionReceiptError as exc:
    assert "observed_source_rank_mismatch" in str(exc)

bad=obs()
bad["selected_inherited_source_rank"]=0
try:
    g.build(prep(),bad,component_version="1.21.5.5.19.34")
    raise AssertionError
except InheritedLineageBranchActionReceiptError as exc:
    assert "observed_inherited_source_rank_mismatch" in str(exc)

bad=obs()
bad["base_sha"]="9"*40
bad["initial_head_sha"]="9"*40
try:
    g.build(prep(),bad,component_version="1.21.5.5.19.34")
    raise AssertionError
except InheritedLineageBranchActionReceiptError as exc:
    assert "observed_base_sha_mismatch" in str(exc)

bad=prep()
bad["selected_inherited_source_kind"]="verified_candidate"
try:
    g.build(bad,obs(),component_version="1.21.5.5.19.34")
    raise AssertionError
except InheritedLineageBranchActionReceiptError as exc:
    assert "inherited_lineage_next_step_fingerprint_mismatch" in str(exc)

changed=dict(r)
changed["selected_inherited_source_kind"]="verified_candidate"
assert "branch_action_receipt_fingerprint_mismatch" in g.verify(changed).reasons

false=dict(r)
false["files_modified"]=True
false.pop("branch_action_receipt_fingerprint")
false["branch_action_receipt_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "files_modified_must_be_false" in g.verify(false).reasons

promoted=dict(r)
promoted["promotion_performed"]=True
promoted.pop("branch_action_receipt_fingerprint")
promoted["branch_action_receipt_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons

print(json.dumps({
    "exact_selected_parent_branch_creation_receipted":"pass",
    "current_source_identity_preserved":"pass",
    "inherited_merge_lineage_preserved":"pass",
    "inherited_candidate_lineage_preserved":"pass",
    "non_inherited_candidate_supported":"pass",
    "receipt_is_deterministic":"pass",
    "current_source_rank_drift_rejected":"pass",
    "inherited_source_rank_drift_rejected":"pass",
    "wrong_branch_base_rejected":"pass",
    "tampered_preparation_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "false_file_write_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
