import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.merged_lineage_stable_parent_guard_adapter import (
    MergedLineageStableParentGuardAdapter,
    MergedLineageStableParentGuardAdapterError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

MERGE="c"*40

def decision(source="verified_merge_commit",rank=1):
    d={
        "schema_version":1,
        "component_version":"1.21.5.5.19.30",
        "decision_kind":"merged_lineage_merge_commit_verification_gate",
        "merge_execution_fingerprint":"a"*64,
        "repository_full_name":"kalitgirl/ZoeOS",
        "pull_request_number":168,
        "expected_head_sha":"164521eb390af89c67afcce1e09fa0acba4f4a0b",
        "base_sha":"ca0348ceeddbc151103888ac5392ea07bc2535b6",
        "merge_commit_sha":MERGE,
        "selected_parent_sha":"ca0348ceeddbc151103888ac5392ea07bc2535b6",
        "selected_source_kind":source,
        "selected_source_rank":rank,
        "merged_lineage_choice_preserved":source=="verified_merge_commit",
        "selection_source_identity_preserved_through_merge_commit_verification":True,
        "validation_candidate_sha":MERGE,
        "validation_status":"completed",
        "validation_conclusion":"success",
        "validation_run":32174743443,
        "validation_number":234,
        "merge_commit_exact_sha_verified":True,
        "repository_validation_completed_success":True,
        "eligible_as_future_stable_parent":True,
        "stable_parent_requires_exact_merge_sha":True,
        "decision_advisory_only":True,
        "repository_action_performed":False,
        "promotion_performed":False,
        "release_performed":False,
        "branch_deleted":False,
    }
    d["merge_commit_verification_fingerprint"]=hashlib.sha256(c(d)).hexdigest()
    return d

a=MergedLineageStableParentGuardAdapter()

g=a.adapt(decision(),component_version="1.21.5.5.19.31")
assert a.verify(g).ok
assert g["candidate_sha"]==MERGE
assert g["source_kind"]=="verified_merge_commit"
assert g["source_rank"]==1
assert g["inherited_source_kind"]=="verified_merge_commit"
assert g["inherited_source_rank"]==1
assert g["inherited_source_identity_preserved"] is True

candidate=a.adapt(
    decision("verified_candidate",0),
    component_version="1.21.5.5.19.31",
)
assert a.verify(candidate).ok
assert candidate["source_kind"]=="verified_merge_commit"
assert candidate["source_rank"]==1
assert candidate["inherited_source_kind"]=="verified_candidate"
assert candidate["inherited_source_rank"]==0

g2=a.adapt(decision(),component_version="1.21.5.5.19.31")
assert g2["repository_verification_guard_fingerprint"]==g["repository_verification_guard_fingerprint"]

bad=decision()
bad["validation_conclusion"]="failure"
try:
    a.adapt(bad,component_version="1.21.5.5.19.31")
    raise AssertionError
except MergedLineageStableParentGuardAdapterError as exc:
    assert "merge_commit_verification_fingerprint_mismatch" in str(exc)

bad=decision()
bad["selected_source_rank"]=0
try:
    a.adapt(bad,component_version="1.21.5.5.19.31")
    raise AssertionError
except MergedLineageStableParentGuardAdapterError as exc:
    assert "merge_commit_verification_fingerprint_mismatch" in str(exc)

changed=dict(g)
changed["inherited_source_kind"]="verified_candidate"
assert "repository_verification_guard_fingerprint_mismatch" in a.verify(changed).reasons

wrong=dict(g)
wrong["source_kind"]="verified_candidate"
wrong.pop("repository_verification_guard_fingerprint")
wrong["repository_verification_guard_fingerprint"]=hashlib.sha256(c(wrong)).hexdigest()
assert "source_kind_must_be_verified_merge_commit" in a.verify(wrong).reasons

wrong_rank=dict(g)
wrong_rank["inherited_source_rank"]=0
wrong_rank.pop("repository_verification_guard_fingerprint")
wrong_rank["repository_verification_guard_fingerprint"]=hashlib.sha256(c(wrong_rank)).hexdigest()
assert "inherited_verified_merge_rank_must_be_one" in a.verify(wrong_rank).reasons

false=dict(g)
false["promotion_performed"]=True
false.pop("repository_verification_guard_fingerprint")
false["repository_verification_guard_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in a.verify(false).reasons

print(json.dumps({
    "verified_merge_decision_adapts_to_stable_parent_guard":"pass",
    "merge_result_is_classified_as_verified_merge_commit":"pass",
    "inherited_merged_lineage_identity_preserved":"pass",
    "inherited_candidate_identity_preserved":"pass",
    "adaptation_is_deterministic":"pass",
    "tampered_validation_decision_rejected":"pass",
    "lineage_rank_tamper_rejected":"pass",
    "guard_tamper_detected":"pass",
    "source_kind_downgrade_rejected":"pass",
    "inherited_rank_mismatch_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
