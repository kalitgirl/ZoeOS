import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.lineage_bound_next_step_preparation import LineageBoundNextStepPreparation,LineageBoundNextStepPreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
SAFE="17835ec0604e2440f053d96a8615bb8018885f6d"; FAILED="15f745760e0041d12deed087564123efd24399d4"
def d():
 x={"schema_version":1,"component_version":"1.21.5.4","source":"stable_lineage_ledger_snapshot","lineage_snapshot_fingerprint":"a"*64,"selected_parent_sha":SAFE,"selected_parent_version":"1.21.5.4","selected_parent_validation_run":31954831545,"selected_parent_validation_number":181,"stable_candidate_count":4,"failed_learning_count":1,"failed_candidate_shas":[FAILED],"selection_rule":"latest_completed_successful_stable_lineage_node","failed_candidates_are_learning_only":True,"failed_candidates_are_parent_ineligible":True,"selection_advisory_only":True,"repository_action_performed":False,"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; x["baseline_adapter_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x
b=LineageBoundNextStepPreparation(); kw=dict(step_id="cognitive-v1.21.5.5-lineage-bound-next-step",step_summary="Prepare the next additive Cognitive Core step from ZoeOS verified lineage.",expected_artifact_version="1.21.5.5",component_version="1.21.5.5")
p=b.build(d(),**kw); assert b.verify(p).ok and p["branch_base_sha"]==SAFE and FAILED in p["failed_candidate_shas"]
assert p["branch_created"] is False and p["repository_writes_performed"] is False
assert b.build(d(),**kw)["next_step_preparation_fingerprint"]==p["next_step_preparation_fingerprint"]
bad=d(); bad["selected_parent_sha"]=FAILED
try: b.build(bad,**kw); raise AssertionError
except LineageBoundNextStepPreparationError as e: assert "baseline_adapter_fingerprint_mismatch" in str(e)
try: b.build(d(),step_id="../danger",step_summary="x",expected_artifact_version="1.21.5.5",component_version="1.21.5.5"); raise AssertionError
except LineageBoundNextStepPreparationError as e: assert "safe_step_id_required" in str(e)
wrong=dict(p); wrong["branch_base_sha"]=FAILED; wrong.pop("next_step_preparation_fingerprint"); wrong["next_step_preparation_fingerprint"]=hashlib.sha256(c(wrong)).hexdigest(); assert "branch_base_must_equal_selected_parent" in b.verify(wrong).reasons
fake=dict(p); fake["branch_created"]=True; fake.pop("next_step_preparation_fingerprint"); fake["next_step_preparation_fingerprint"]=hashlib.sha256(c(fake)).hexdigest(); assert "branch_created_must_be_false" in b.verify(fake).reasons
write=dict(p); write["repository_writes_performed"]=True; write.pop("next_step_preparation_fingerprint"); write["next_step_preparation_fingerprint"]=hashlib.sha256(c(write)).hexdigest(); assert "repository_writes_performed_must_be_false" in b.verify(write).reasons
a=dict(p); a["merge_authority"]=True; a.pop("next_step_preparation_fingerprint"); a["next_step_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(a).reasons
print(json.dumps({"lineage_selected_parent_becomes_branch_base":"pass","failed_sibling_remains_learning_only":"pass","preparation_is_deterministic":"pass","tampered_baseline_rejected":"pass","unsafe_step_id_rejected":"pass","wrong_branch_base_rejected":"pass","false_branch_created_claim_rejected":"pass","false_repository_write_claim_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
