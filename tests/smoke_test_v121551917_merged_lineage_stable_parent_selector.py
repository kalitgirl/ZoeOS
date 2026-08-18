import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.merged_lineage_stable_parent_selector import (
    MergedLineageStableParentSelector,
    MergedLineageStableParentSelectorError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def guard(sha,number,run,source="verified_candidate"):
    g={
        "schema_version":1,
        "component_version":"1.21.5.5.19.16",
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
    }
    if source=="verified_merge_commit":
        g["source_merge_commit_verification_fingerprint"]="a"*64
        g["source_pull_request_number"]=154
    g["repository_verification_guard_fingerprint"]=hashlib.sha256(c(g)).hexdigest()
    return g

s=MergedLineageStableParentSelector()

candidate=guard("1"*40,220,32101699025,"verified_candidate")
merged=guard("2"*40,220,32101699025,"verified_merge_commit")
r=s.select([candidate,merged],component_version="1.21.5.5.19.17")
assert s.verify(r).ok
assert r["selected_parent_sha"]=="2"*40
assert r["selected_source_kind"]=="verified_merge_commit"

newer=guard("3"*40,221,32110000000,"verified_candidate")
r2=s.select([merged,newer],component_version="1.21.5.5.19.17")
assert r2["selected_parent_sha"]=="3"*40

later_run=guard("4"*40,220,32101699026,"verified_candidate")
r3=s.select([merged,later_run],component_version="1.21.5.5.19.17")
assert r3["selected_parent_sha"]=="4"*40

a=s.select([candidate,merged],component_version="1.21.5.5.19.17")
b=s.select([merged,candidate],component_version="1.21.5.5.19.17")
assert a["stable_parent_selection_fingerprint"]==b["stable_parent_selection_fingerprint"]

bad=merged.copy()
bad["validation_number"]=999
try:
    s.select([bad],component_version="1.21.5.5.19.17")
    raise AssertionError("tampered guard accepted")
except MergedLineageStableParentSelectorError as exc:
    assert "guard_fingerprint_mismatch" in str(exc)

bad=guard("5"*40,220,32101699025,"verified_merge_commit")
bad["source_merge_commit_verification_fingerprint"]="short"
bad.pop("repository_verification_guard_fingerprint")
bad["repository_verification_guard_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    s.select([bad],component_version="1.21.5.5.19.17")
    raise AssertionError("invalid merge proof accepted")
except MergedLineageStableParentSelectorError as exc:
    assert "source_merge_verification_fingerprint_required" in str(exc)

try:
    s.select([candidate,candidate],component_version="1.21.5.5.19.17")
    raise AssertionError("duplicate SHA accepted")
except MergedLineageStableParentSelectorError as exc:
    assert "duplicate_candidate_sha" in str(exc)

changed=dict(r)
changed["selected_parent_sha"]="9"*40
assert "stable_parent_selection_fingerprint_mismatch" in s.verify(changed).reasons

false=dict(r)
false["promotion_performed"]=True
false.pop("stable_parent_selection_fingerprint")
false["stable_parent_selection_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in s.verify(false).reasons

print(json.dumps({
    "verified_merge_wins_exact_validation_tie":"pass",
    "newer_validation_number_outranks_merge_preference":"pass",
    "later_validation_run_outranks_merge_preference":"pass",
    "selection_is_order_independent_and_deterministic":"pass",
    "tampered_guard_rejected":"pass",
    "invalid_merge_source_proof_rejected":"pass",
    "duplicate_candidate_sha_rejected":"pass",
    "selection_tamper_detected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
