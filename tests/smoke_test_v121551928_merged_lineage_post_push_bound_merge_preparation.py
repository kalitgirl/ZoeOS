import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_post_push_bound_merge_preparation import (
    MergedLineagePostPushBoundMergePreparation,
    MergedLineagePostPushBoundMergePreparationError,
)
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

HEAD="efcc40e343bdcb32640e731e1557f5b712cabd72"
BASE="48399d34b74f9dc7a7e6bcfd498cc454b6d87839"
HEAD_BRANCH="agent/cognitive-v1-21-5-5-19-27-merged-lineage-post-push-verification-gate"
BASE_BRANCH="agent/cognitive-v1-21-5-5-19-26-merged-lineage-exact-sha-non-force-push-executor"

def decision(source="verified_merge_commit",rank=1):
    d={
        "schema_version":1,"component_version":"1.21.5.5.19.27",
        "decision_kind":"merged_lineage_post_push_verification_gate",
        "push_execution_fingerprint":"a"*64,"remote_name":"origin",
        "target_branch":HEAD_BRANCH,"pushed_commit_sha":HEAD,"observed_remote_sha":HEAD,
        "selected_parent_sha":BASE,"selected_source_kind":source,"selected_source_rank":rank,
        "merged_lineage_choice_preserved":source=="verified_merge_commit",
        "selection_source_identity_preserved_through_post_push_verification":True,
        "validation_candidate_sha":HEAD,"validation_status":"completed","validation_conclusion":"success",
        "validation_run":32158782518,"validation_number":231,
        "remote_still_matches_pushed_sha":True,"repository_validation_matches_pushed_sha":True,
        "repository_validation_completed_success":True,"merge_preparation_permitted_next":True,
        "stable_promotion_permitted_next":False,"decision_advisory_only":True,
        "merge_performed":False,"promotion_performed":False,"release_performed":False,"push_performed":False,
    }
    d["post_push_verification_fingerprint"]=hashlib.sha256(c(d)).hexdigest()
    return d

def pr():
    return {"url":"https://github.com/kalitgirl/ZoeOS/pull/165","number":165,"state":"open","merged":False,
            "mergeable":True,"draft":True,"base":BASE_BRANCH,"base_sha":BASE,"head":HEAD_BRANCH,"head_sha":HEAD}

g=MergedLineagePostPushBoundMergePreparation()
p=g.build(decision(),pr(),intended_base_branch=BASE_BRANCH,intended_base_sha=BASE,component_version="1.21.5.5.19.28")
assert g.verify(p).ok
assert p["selected_source_kind"]=="verified_merge_commit" and p["selected_source_rank"]==1
assert p["selection_source_identity_preserved_through_merge_preparation"] is True
assert p["stable_promotion_permitted_next"] is False

assert g.verify(g.build(decision("verified_candidate",0),pr(),intended_base_branch=BASE_BRANCH,intended_base_sha=BASE,component_version="1.21.5.5.19.28")).ok

for key,val,needle in [
    ("head_sha","9"*40,"pull_request_head_sha_mismatch"),
    ("base_sha","9"*40,"pull_request_base_sha_mismatch"),
    ("base","main","pull_request_base_branch_mismatch"),
    ("draft",False,"pull_request_must_remain_draft"),
    ("mergeable",False,"pull_request_must_be_mergeable"),
]:
    bad=pr(); bad[key]=val
    try:
        g.build(decision(),bad,intended_base_branch=BASE_BRANCH,intended_base_sha=BASE,component_version="1.21.5.5.19.28")
        raise AssertionError
    except MergedLineagePostPushBoundMergePreparationError as exc:
        assert needle in str(exc)

bad=decision(); bad["selected_source_rank"]=0
try:
    g.build(bad,pr(),intended_base_branch=BASE_BRANCH,intended_base_sha=BASE,component_version="1.21.5.5.19.28")
    raise AssertionError
except MergedLineagePostPushBoundMergePreparationError as exc:
    assert "post_push_verification_fingerprint_mismatch" in str(exc)

changed=dict(p); changed["selected_source_rank"]=0
assert "merge_preparation_fingerprint_mismatch" in g.verify(changed).reasons

false=dict(p); false["merge_performed"]=True
false.pop("merge_preparation_fingerprint")
false["merge_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "merge_performed_must_be_false" in g.verify(false).reasons

promoted=dict(p); promoted["stable_promotion_permitted_next"]=True
promoted.pop("merge_preparation_fingerprint")
promoted["merge_preparation_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "stable_promotion_must_remain_blocked" in g.verify(promoted).reasons

print(json.dumps({
    "exact_pr_identity_allows_merge_preparation":"pass",
    "merged_lineage_source_identity_preserved":"pass",
    "ordinary_verified_candidate_identity_supported":"pass",
    "pr_head_sha_drift_rejected":"pass",
    "pr_base_sha_drift_rejected":"pass",
    "pr_base_branch_drift_rejected":"pass",
    "non_draft_pr_rejected":"pass",
    "unmergeable_pr_rejected":"pass",
    "lineage_rank_tamper_rejected":"pass",
    "preparation_tamper_detected":"pass",
    "false_merge_claim_rejected":"pass",
    "stable_promotion_remains_blocked":"pass"
},indent=2))
