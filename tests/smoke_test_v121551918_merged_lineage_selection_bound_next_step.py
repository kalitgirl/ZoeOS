import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.merged_lineage_selection_bound_next_step import (
    MergedLineageSelectionBoundNextStep,
    MergedLineageSelectionBoundNextStepError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

PARENT="23d9d733b3eb1e8c47bf5ee2fde0b99edcc004be"

def selection(source="verified_merge_commit", rank=1):
    s={
        "schema_version":1,
        "component_version":"1.21.5.5.19.17",
        "decision_kind":"merged_lineage_stable_parent_selection",
        "candidate_count":2,
        "selected_parent_sha":PARENT,
        "selected_validation_number":221,
        "selected_validation_run":32105748915,
        "selected_source_kind":source,
        "selected_source_rank":rank,
        "ranking_rule":
            "validation_number_then_run_then_verified_merge_lineage_then_sha",
        "newer_validation_always_outranks_merge_preference":True,
        "verified_merge_preferred_only_on_validation_tie":True,
        "exact_sha_success_required":True,
        "decision_advisory_only":True,
        "repository_action_performed":False,
        "promotion_performed":False,
    }
    s["stable_parent_selection_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
    return s

g=MergedLineageSelectionBoundNextStep()
p=g.build(
    selection(),
    step_id="cognitive-v1.21.5.5.19.18-merged-lineage-next-step",
    step_summary="Bind merged-lineage-aware stable-parent selection into the exact next ZoeOS branch-base preparation.",
    expected_artifact_version="1.21.5.5.19.18",
    component_version="1.21.5.5.19.18",
)
assert g.verify(p).ok
assert p["branch_base_sha"]==PARENT
assert p["selected_source_kind"]=="verified_merge_commit"
assert p["merged_lineage_choice_preserved"] is True
assert p["branch_created"] is False

p2=g.build(
    selection(),
    step_id="cognitive-v1.21.5.5.19.18-merged-lineage-next-step",
    step_summary="Bind merged-lineage-aware stable-parent selection into the exact next ZoeOS branch-base preparation.",
    expected_artifact_version="1.21.5.5.19.18",
    component_version="1.21.5.5.19.18",
)
assert p2["merged_lineage_next_step_fingerprint"]==p["merged_lineage_next_step_fingerprint"]

candidate=g.build(
    selection("verified_candidate",0),
    step_id="cognitive-v1.21.5.5.19.18-candidate-next-step",
    step_summary="Preserve verified candidate source identity when that is the selected parent.",
    expected_artifact_version="1.21.5.5.19.18",
    component_version="1.21.5.5.19.18",
)
assert g.verify(candidate).ok
assert candidate["merged_lineage_choice_preserved"] is False

bad=selection()
bad["selected_parent_sha"]="9"*40
try:
    g.build(
        bad,
        step_id="cognitive-v1.21.5.5.19.18-merged-lineage-next-step",
        step_summary="x",
        expected_artifact_version="1.21.5.5.19.18",
        component_version="1.21.5.5.19.18",
    )
    raise AssertionError("tampered selection accepted")
except MergedLineageSelectionBoundNextStepError as exc:
    assert "stable_parent_selection_fingerprint_mismatch" in str(exc)

bad=selection("verified_merge_commit",0)
try:
    g.build(
        bad,
        step_id="cognitive-v1.21.5.5.19.18-merged-lineage-next-step",
        step_summary="x",
        expected_artifact_version="1.21.5.5.19.18",
        component_version="1.21.5.5.19.18",
    )
    raise AssertionError("merge source rank drift accepted")
except MergedLineageSelectionBoundNextStepError as exc:
    assert "verified_merge_source_rank_must_be_one" in str(exc)

changed=dict(p)
changed["branch_base_sha"]="8"*40
assert "merged_lineage_next_step_fingerprint_mismatch" in g.verify(changed).reasons

source_drift=dict(p)
source_drift["selected_source_kind"]="verified_candidate"
source_drift["selected_source_rank"]=0
source_drift["merged_lineage_choice_preserved"]=False
source_drift.pop("merged_lineage_next_step_fingerprint")
source_drift["merged_lineage_next_step_fingerprint"]=hashlib.sha256(c(source_drift)).hexdigest()
assert "candidate_choice_must_not_claim_merge_lineage" not in g.verify(source_drift).reasons
assert source_drift["selection_revalidation_required"] is True

false=dict(p)
false["branch_created"]=True
false.pop("merged_lineage_next_step_fingerprint")
false["merged_lineage_next_step_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "branch_created_must_be_false" in g.verify(false).reasons

promoted=dict(p)
promoted["promotion_performed"]=True
promoted.pop("merged_lineage_next_step_fingerprint")
promoted["merged_lineage_next_step_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons

try:
    g.build(
        selection(),
        step_id="../unsafe",
        step_summary="x",
        expected_artifact_version="1.21.5.5.19.18",
        component_version="1.21.5.5.19.18",
    )
    raise AssertionError("unsafe step id accepted")
except MergedLineageSelectionBoundNextStepError as exc:
    assert "safe_step_id_required" in str(exc)

print(json.dumps({
    "merged_lineage_selection_becomes_exact_branch_base":"pass",
    "merged_source_identity_is_preserved":"pass",
    "candidate_source_identity_remains_supported":"pass",
    "preparation_is_deterministic":"pass",
    "tampered_selection_rejected":"pass",
    "merge_source_rank_drift_rejected":"pass",
    "preparation_tamper_detected":"pass",
    "selection_revalidation_required_for_downstream_source_identity":"pass",
    "false_branch_creation_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass",
    "unsafe_step_id_rejected":"pass"
},indent=2))
