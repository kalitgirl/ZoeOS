import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.inherited_lineage_aware_stable_parent_selector import (
    InheritedLineageAwareStableParentSelector,
    InheritedLineageAwareStableParentSelectorError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def guard(sha,number,run,source="verified_candidate",inherited=None):
    g={
        "schema_version":1,
        "component_version":"1.21.5.5.19.31",
        "decision_kind":"repository_verification_state_guard",
        "candidate_sha":sha,
        "status":"completed",
        "conclusion":"success",
        "validation_run":run,
        "validation_number":number,
        "reported_status_count":1,
        "classification":"verified_stable",
        "eligible_as_stable_parent":True,
        "next_safe_action":"eligible_as_stable_parent",
        "missing_or_pending_is_not_success":True,
        "completed_non_success_is_not_success":True,
        "exact_sha_success_required":True,
        "decision_advisory_only":True,
        "repository_action_performed":False,
        "promotion_performed":False,
        "source_kind":source,
        "source_rank":1 if source=="verified_merge_commit" else 0,
    }
    if source=="verified_merge_commit":
        g["source_merge_commit_verification_fingerprint"]="a"*64
        g["source_pull_request_number"]=169
    if inherited is not None:
        g["inherited_source_kind"]=inherited
        g["inherited_source_rank"]=(
            1 if inherited=="verified_merge_commit" else 0
        )
        g["inherited_source_identity_preserved"]=True
        g["merge_result_reclassified_as_verified_merge_commit"]=True
    g["repository_verification_guard_fingerprint"]=hashlib.sha256(c(g)).hexdigest()
    return g

s=InheritedLineageAwareStableParentSelector()

merged_cycle=guard(
    "1"*40,235,32180077939,
    "verified_merge_commit",
    "verified_merge_commit",
)
candidate=guard(
    "2"*40,235,32180077939,
    "verified_candidate",
)
result=s.select(
    [candidate,merged_cycle],
    component_version="1.21.5.5.19.32",
)
assert s.verify(result).ok
assert result["selected_parent_sha"]=="1"*40
assert result["selected_source_kind"]=="verified_merge_commit"
assert result["selected_has_inherited_lineage"] is True
assert (
    result["selected_inherited_source_kind"]
    =="verified_merge_commit"
)

inherited_candidate=guard(
    "3"*40,235,32180077939,
    "verified_merge_commit",
    "verified_candidate",
)
assert s.verify(
    s.select(
        [inherited_candidate],
        component_version="1.21.5.5.19.32",
    )
).ok

newer=guard(
    "4"*40,236,32190000000,
    "verified_candidate",
)
fresh=s.select(
    [merged_cycle,newer],
    component_version="1.21.5.5.19.32",
)
assert fresh["selected_parent_sha"]=="4"*40

later=guard(
    "5"*40,235,32180077940,
    "verified_candidate",
)
later_result=s.select(
    [merged_cycle,later],
    component_version="1.21.5.5.19.32",
)
assert later_result["selected_parent_sha"]=="5"*40

a=s.select(
    [candidate,merged_cycle],
    component_version="1.21.5.5.19.32",
)
b=s.select(
    [merged_cycle,candidate],
    component_version="1.21.5.5.19.32",
)
assert (
    a["stable_parent_selection_fingerprint"]
    ==b["stable_parent_selection_fingerprint"]
)

bad=guard(
    "6"*40,235,32180077939,
    "verified_merge_commit",
    "verified_merge_commit",
)
bad["inherited_source_rank"]=0
bad.pop("repository_verification_guard_fingerprint")
bad["repository_verification_guard_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    s.select([bad],component_version="1.21.5.5.19.32")
    raise AssertionError
except InheritedLineageAwareStableParentSelectorError as exc:
    assert "inherited_source_rank_mismatch" in str(exc)

bad=guard(
    "7"*40,235,32180077939,
    "verified_candidate",
)
bad["inherited_source_kind"]="verified_candidate"
bad["inherited_source_rank"]=0
bad["inherited_source_identity_preserved"]=True
bad["merge_result_reclassified_as_verified_merge_commit"]=True
bad.pop("repository_verification_guard_fingerprint")
bad["repository_verification_guard_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    s.select([bad],component_version="1.21.5.5.19.32")
    raise AssertionError
except InheritedLineageAwareStableParentSelectorError as exc:
    assert "inherited_provenance_requires_merge_result_source" in str(exc)

bad=guard(
    "8"*40,235,32180077939,
    "verified_merge_commit",
    "verified_candidate",
)
bad["merge_result_reclassified_as_verified_merge_commit"]=False
bad.pop("repository_verification_guard_fingerprint")
bad["repository_verification_guard_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    s.select([bad],component_version="1.21.5.5.19.32")
    raise AssertionError
except InheritedLineageAwareStableParentSelectorError as exc:
    assert "merge_result_reclassification_proof_required" in str(exc)

changed=dict(merged_cycle)
changed["inherited_source_kind"]="verified_candidate"
try:
    s.select([changed],component_version="1.21.5.5.19.32")
    raise AssertionError
except InheritedLineageAwareStableParentSelectorError as exc:
    assert "guard_fingerprint_mismatch" in str(exc)

try:
    s.select(
        [candidate,candidate],
        component_version="1.21.5.5.19.32",
    )
    raise AssertionError
except InheritedLineageAwareStableParentSelectorError as exc:
    assert "duplicate_candidate_sha" in str(exc)

changed_result=dict(result)
changed_result["selected_inherited_source_rank"]=0
assert (
    "stable_parent_selection_fingerprint_mismatch"
    in s.verify(changed_result).reasons
)

false=dict(result)
false["promotion_performed"]=True
false.pop("stable_parent_selection_fingerprint")
false["stable_parent_selection_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in s.verify(false).reasons

print(json.dumps({
    "repeated_merged_lineage_provenance_validated":"pass",
    "inherited_candidate_provenance_supported":"pass",
    "newer_validation_number_still_wins":"pass",
    "later_validation_run_still_wins":"pass",
    "merge_preference_remains_tie_break_only":"pass",
    "selection_is_order_independent":"pass",
    "inherited_rank_mismatch_rejected":"pass",
    "candidate_cannot_claim_inherited_merge_provenance":"pass",
    "missing_merge_reclassification_proof_rejected":"pass",
    "guard_tamper_detected":"pass",
    "duplicate_candidate_sha_rejected":"pass",
    "selection_tamper_detected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
