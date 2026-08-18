import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.merged_lineage_commit_verification_push_preparation import (
    MergedLineageCommitVerificationPushPreparation,
    MergedLineageCommitVerificationPushPreparationError,
)

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

COMMIT="0d6f27deee05a75b16d0e9c4b6286bb6a28c8d70"
PARENT="11baef6cfa9814d811c5025023afcf83449873d8"
BRANCH="agent/cognitive-v1-21-5-5-19-24-merged-lineage-staging-bound-commit-executor"

def receipt(source="verified_merge_commit",rank=1):
    r={
        "schema_version":1,
        "component_version":"1.21.5.5.19.24",
        "record_kind":"merged_lineage_staging_bound_commit_execution_receipt",
        "staging_execution_fingerprint":"a"*64,
        "commit_preparation_fingerprint":"b"*64,
        "branch_name":BRANCH,
        "selected_parent_sha":PARENT,
        "selected_source_kind":source,
        "selected_source_rank":rank,
        "merged_lineage_choice_preserved":source=="verified_merge_commit",
        "selection_source_identity_preserved_through_commit":True,
        "parent_commit_sha":PARENT,
        "commit_sha":COMMIT,
        "commit_message":"add merged-lineage staging-bound commit executor",
        "committed_paths":["tests/a.py","zoeos_integration/a.py"],
        "committed_hashes":{"tests/a.py":"c"*64,"zoeos_integration/a.py":"d"*64},
        "exact_staged_set_reverified_before_commit":True,
        "exact_staged_hashes_reverified_before_commit":True,
        "exact_committed_path_set_verified":True,
        "index_clean_after_commit":True,
        "commit_created":True,
        "push_performed":False,
        "merge_performed":False,
        "promotion_performed":False,
        "remote_mutation_performed":False,
    }
    r["commit_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
    return r

def evidence(candidate=COMMIT,status="completed",conclusion="success"):
    return {
        "candidate_sha":candidate,
        "status":status,
        "conclusion":conclusion,
        "validation_run":32140928457,
        "validation_number":228,
    }

g=MergedLineageCommitVerificationPushPreparation()
p=g.build(
    receipt(),evidence(),
    remote_name="origin",
    target_branch=BRANCH,
    component_version="1.21.5.5.19.25",
)
assert g.verify(p).ok
assert p["selected_source_kind"]=="verified_merge_commit"
assert p["selected_source_rank"]==1
assert p["selection_source_identity_preserved_through_push_preparation"] is True
assert p["push_permitted_next"] is True
assert p["push_performed"] is False

p2=g.build(
    receipt(),evidence(),
    remote_name="origin",
    target_branch=BRANCH,
    component_version="1.21.5.5.19.25",
)
assert p2["push_preparation_fingerprint"]==p["push_preparation_fingerprint"]

candidate=g.build(
    receipt("verified_candidate",0),evidence(),
    remote_name="origin",target_branch=BRANCH,
    component_version="1.21.5.5.19.25",
)
assert g.verify(candidate).ok

for ev,needle in [
    (evidence(candidate="9"*40),"validation_candidate_sha_mismatch"),
    (evidence(status="in_progress",conclusion=""),"validation_status_must_be_completed"),
    (evidence(conclusion="failure"),"validation_conclusion_must_be_success"),
]:
    try:
        g.build(receipt(),ev,remote_name="origin",target_branch=BRANCH,component_version="1.21.5.5.19.25")
        raise AssertionError
    except MergedLineageCommitVerificationPushPreparationError as exc:
        assert needle in str(exc)

bad=receipt(); bad["selected_source_rank"]=0
try:
    g.build(bad,evidence(),remote_name="origin",target_branch=BRANCH,component_version="1.21.5.5.19.25")
    raise AssertionError
except MergedLineageCommitVerificationPushPreparationError as exc:
    assert "commit_execution_fingerprint_mismatch" in str(exc)

try:
    g.build(receipt(),evidence(),remote_name="upstream",target_branch=BRANCH,component_version="1.21.5.5.19.25")
    raise AssertionError
except MergedLineageCommitVerificationPushPreparationError as exc:
    assert "remote_name_must_be_origin" in str(exc)

changed=dict(p); changed["selected_source_rank"]=0
assert "push_preparation_fingerprint_mismatch" in g.verify(changed).reasons

false=dict(p); false["push_performed"]=True
false.pop("push_preparation_fingerprint")
false["push_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "push_performed_must_be_false" in g.verify(false).reasons

promoted=dict(p); promoted["promotion_performed"]=True
promoted.pop("push_preparation_fingerprint")
promoted["push_preparation_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons

print(json.dumps({
    "exact_commit_success_validation_allows_push_preparation":"pass",
    "merged_lineage_source_identity_preserved":"pass",
    "ordinary_verified_candidate_identity_supported":"pass",
    "preparation_is_deterministic":"pass",
    "wrong_validation_sha_rejected":"pass",
    "pending_validation_rejected":"pass",
    "failed_validation_rejected":"pass",
    "lineage_rank_tamper_rejected":"pass",
    "wrong_remote_rejected":"pass",
    "preparation_tamper_detected":"pass",
    "false_push_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
