import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.inherited_lineage_selection_bound_next_step import (
    InheritedLineageSelectionBoundNextStep,
    InheritedLineageSelectionBoundNextStepError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

PARENT="b319e1911fbdc9aef168f4f70e6783c527b7f172"

def selection(source="verified_merge_commit", inherited="verified_merge_commit"):
    inherited_present = inherited is not None
    s={
        "schema_version":1,
        "component_version":"1.21.5.5.19.32",
        "decision_kind":"inherited_lineage_aware_stable_parent_selection",
        "candidate_count":2,
        "selected_parent_sha":PARENT,
        "selected_validation_number":236,
        "selected_validation_run":32186390919,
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
        "ranking_rule":
            "validation_number_then_run_then_verified_merge_lineage_then_sha",
        "inherited_lineage_is_integrity_only_not_rank_input":True,
        "newer_validation_always_outranks_merge_preference":True,
        "verified_merge_preferred_only_on_validation_tie":True,
        "exact_sha_success_required":True,
        "decision_advisory_only":True,
        "repository_action_performed":False,
        "promotion_performed":False,
    }
    s["stable_parent_selection_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
    return s

g=InheritedLineageSelectionBoundNextStep()

p=g.build(
    selection(),
    step_id="cognitive-v1.21.5.5.19.33-inherited-lineage-next-step",
    step_summary="Preserve current and inherited stable-parent provenance in the exact next ZoeOS branch-base preparation.",
    expected_artifact_version="1.21.5.5.19.33",
    component_version="1.21.5.5.19.33",
)
assert g.verify(p).ok
assert p["branch_base_sha"]==PARENT
assert p["selected_source_kind"]=="verified_merge_commit"
assert p["selected_inherited_source_kind"]=="verified_merge_commit"
assert p["current_and_inherited_provenance_preserved"] is True

p2=g.build(
    selection(),
    step_id="cognitive-v1.21.5.5.19.33-inherited-lineage-next-step",
    step_summary="Preserve current and inherited stable-parent provenance in the exact next ZoeOS branch-base preparation.",
    expected_artifact_version="1.21.5.5.19.33",
    component_version="1.21.5.5.19.33",
)
assert (
    p2["inherited_lineage_next_step_fingerprint"]
    ==p["inherited_lineage_next_step_fingerprint"]
)

candidate=g.build(
    selection("verified_candidate",None),
    step_id="cognitive-v1.21.5.5.19.33-candidate-next-step",
    step_summary="Preserve ordinary verified candidate provenance without claiming inherited lineage.",
    expected_artifact_version="1.21.5.5.19.33",
    component_version="1.21.5.5.19.33",
)
assert g.verify(candidate).ok
assert candidate["selected_has_inherited_lineage"] is False

inherited_candidate=g.build(
    selection("verified_merge_commit","verified_candidate"),
    step_id="cognitive-v1.21.5.5.19.33-inherited-candidate-next-step",
    step_summary="Preserve inherited verified-candidate provenance on a merge-result parent.",
    expected_artifact_version="1.21.5.5.19.33",
    component_version="1.21.5.5.19.33",
)
assert g.verify(inherited_candidate).ok
assert (
    inherited_candidate["selected_inherited_source_kind"]
    =="verified_candidate"
)

bad=selection()
bad["selected_inherited_source_rank"]=0
try:
    g.build(
        bad,
        step_id="cognitive-v1.21.5.5.19.33-inherited-lineage-next-step",
        step_summary="x",
        expected_artifact_version="1.21.5.5.19.33",
        component_version="1.21.5.5.19.33",
    )
    raise AssertionError
except InheritedLineageSelectionBoundNextStepError as exc:
    assert "stable_parent_selection_fingerprint_mismatch" in str(exc)

bad=selection("verified_candidate","verified_candidate")
bad.pop("stable_parent_selection_fingerprint")
bad["stable_parent_selection_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    g.build(
        bad,
        step_id="cognitive-v1.21.5.5.19.33-invalid-next-step",
        step_summary="x",
        expected_artifact_version="1.21.5.5.19.33",
        component_version="1.21.5.5.19.33",
    )
    raise AssertionError
except InheritedLineageSelectionBoundNextStepError as exc:
    assert "inherited_lineage_requires_merge_result_source" in str(exc)

changed=dict(p)
changed["selected_inherited_source_kind"]="verified_candidate"
assert (
    "inherited_lineage_next_step_fingerprint_mismatch"
    in g.verify(changed).reasons
)

false=dict(p)
false["branch_created"]=True
false.pop("inherited_lineage_next_step_fingerprint")
false["inherited_lineage_next_step_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "branch_created_must_be_false" in g.verify(false).reasons

promoted=dict(p)
promoted["promotion_performed"]=True
promoted.pop("inherited_lineage_next_step_fingerprint")
promoted["inherited_lineage_next_step_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons

try:
    g.build(
        selection(),
        step_id="../unsafe",
        step_summary="x",
        expected_artifact_version="1.21.5.5.19.33",
        component_version="1.21.5.5.19.33",
    )
    raise AssertionError
except InheritedLineageSelectionBoundNextStepError as exc:
    assert "safe_step_id_required" in str(exc)

print(json.dumps({
    "exact_selected_parent_becomes_only_branch_base":"pass",
    "current_source_identity_preserved":"pass",
    "inherited_merge_lineage_preserved":"pass",
    "inherited_candidate_lineage_preserved":"pass",
    "non_inherited_candidate_remains_supported":"pass",
    "preparation_is_deterministic":"pass",
    "tampered_inherited_rank_rejected":"pass",
    "ordinary_candidate_cannot_claim_inherited_lineage":"pass",
    "preparation_tamper_detected":"pass",
    "false_branch_creation_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass",
    "unsafe_step_id_rejected":"pass"
},indent=2))
