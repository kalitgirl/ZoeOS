import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.selection_bound_next_step import SelectionBoundNextStep,SelectionBoundNextStepError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
VERIFIED="de73df1f69808f0644307f27e5b0e23e6c8ee38f"; PENDING="56f99a0f8f925c1edf2b0886ad4db87bb99003e7"; FAILED="827b846b6f35d2ddaa60501577efe04d9400c113"
def selection():
 s={"schema_version":1,"component_version":"1.21.5.5.19.2","decision_kind":"stable_parent_fallback_selection","candidate_count":3,"eligible_count":1,"selected_parent_sha":VERIFIED,"selected_validation_run":32027000000,"selected_validation_number":202,"selected_classification":"verified_stable","skipped_candidates":[{"candidate_sha":PENDING,"classification":"unverified_pending","status":"pending","conclusion":"","reason":"hold_and_recheck_exact_sha"},{"candidate_sha":FAILED,"classification":"verified_non_success","status":"completed","conclusion":"failure","reason":"quarantine_or_repair_candidate"}],"selection_rule":"highest_completed_success_validation_then_run_then_sha","pending_candidates_are_skipped":True,"completed_non_success_candidates_are_skipped":True,"fallback_to_latest_verified_stable":True,"decision_advisory_only":True,"repository_action_performed":False,"branch_creation_performed":False,"promotion_performed":False}
 s["stable_parent_selection_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s
b=SelectionBoundNextStep(); p=b.build(selection(),step_id="cognitive-v1.21.5.5.19.3-selection-bound-next-step",step_summary="Bind ZoeOS next-step preparation to the exact verified stable-parent fallback decision.",expected_artifact_version="1.21.5.5.19.3",component_version="1.21.5.5.19.3")
assert b.verify(p).ok and p["branch_base_sha"]==VERIFIED and PENDING in p["skipped_candidate_shas"] and FAILED in p["skipped_candidate_shas"] and p["branch_created"] is False
p2=b.build(selection(),step_id="cognitive-v1.21.5.5.19.3-selection-bound-next-step",step_summary="Bind ZoeOS next-step preparation to the exact verified stable-parent fallback decision.",expected_artifact_version="1.21.5.5.19.3",component_version="1.21.5.5.19.3"); assert p2["selection_bound_next_step_fingerprint"]==p["selection_bound_next_step_fingerprint"]
bad=selection(); bad["selected_parent_sha"]=PENDING
try:
 b.build(bad,step_id="cognitive-v1.21.5.5.19.3-selection-bound-next-step",step_summary="x",expected_artifact_version="1.21.5.5.19.3",component_version="1.21.5.5.19.3"); raise AssertionError
except SelectionBoundNextStepError as e: assert "stable_parent_selection_fingerprint_mismatch" in str(e)
wrong=dict(p); wrong["branch_base_sha"]=PENDING; wrong.pop("selection_bound_next_step_fingerprint"); wrong["selection_bound_next_step_fingerprint"]=hashlib.sha256(c(wrong)).hexdigest(); assert "branch_base_must_equal_selected_parent" in b.verify(wrong).reasons
skipped=dict(p); skipped["skipped_candidate_shas"].append(VERIFIED); skipped.pop("selection_bound_next_step_fingerprint"); skipped["selection_bound_next_step_fingerprint"]=hashlib.sha256(c(skipped)).hexdigest(); assert "selected_parent_cannot_be_skipped_candidate" in b.verify(skipped).reasons
cmd=dict(p); cmd["branch_created"]=True; cmd.pop("selection_bound_next_step_fingerprint"); cmd["selection_bound_next_step_fingerprint"]=hashlib.sha256(c(cmd)).hexdigest(); assert "branch_created_must_be_false" in b.verify(cmd).reasons
authority=dict(p); authority["promotion_authority"]=True; authority.pop("selection_bound_next_step_fingerprint"); authority["selection_bound_next_step_fingerprint"]=hashlib.sha256(c(authority)).hexdigest(); assert "promotion_authority_must_be_false" in b.verify(authority).reasons
try:
 b.build(selection(),step_id="../danger",step_summary="x",expected_artifact_version="1.21.5.5.19.3",component_version="1.21.5.5.19.3"); raise AssertionError
except SelectionBoundNextStepError as e: assert "safe_step_id_required" in str(e)
print(json.dumps({"verified_parent_becomes_exact_branch_base":"pass","pending_and_failed_candidates_remain_parent_ineligible":"pass","preparation_is_deterministic":"pass","tampered_selection_rejected":"pass","wrong_branch_base_rejected":"pass","selected_parent_in_skipped_set_rejected":"pass","false_branch_created_claim_rejected":"pass","authority_escalation_rejected":"pass","unsafe_step_id_rejected":"pass"},indent=2))
