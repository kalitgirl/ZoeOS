import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_branch_action_receipt import MergedLineageBranchActionReceipt,MergedLineageBranchActionReceiptError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="608df9d6dd987e50d21e531bc221600c81bfec79"; BRANCH="agent/cognitive-v1-21-5-5-19-19-merged-lineage-branch-action-receipt"
def prep(source="verified_merge_commit",rank=1):
 p={"schema_version":1,"component_version":"1.21.5.5.19.18","record_kind":"merged_lineage_selection_bound_next_step","stable_parent_selection_fingerprint":"a"*64,"selected_parent_sha":PARENT,"selected_validation_number":222,"selected_validation_run":32109628133,"selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":source=="verified_merge_commit","ranking_rule":"validation_number_then_run_then_verified_merge_lineage_then_sha","step_id":"cognitive-v1.21.5.5.19.19-merged-lineage-branch-action-receipt","step_summary":"Preserve merged-lineage stable-parent identity across the real branch creation boundary.","expected_artifact_version":"1.21.5.5.19.19","suggested_branch_name":BRANCH,"branch_base_sha":PARENT,"branch_base_must_equal_selected_parent":True,"selection_source_kind_must_be_preserved":True,"selection_source_rank_must_be_preserved":True,"selection_revalidation_required":True,"preparation_only":True,"branch_created":False,"files_modified":False,"repository_action_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 p["merged_lineage_next_step_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
def obs(source="verified_merge_commit",rank=1,base=PARENT,head=PARENT): return {"branch_name":BRANCH,"base_sha":base,"initial_head_sha":head,"selected_source_kind":source,"selected_source_rank":rank,"action":"create_branch","success":True,"files_modified":False,"commits_created":False}
g=MergedLineageBranchActionReceipt(); r=g.build(prep(),obs(),component_version="1.21.5.5.19.19")
assert g.verify(r).ok and r["base_sha"]==PARENT and r["selected_source_kind"]=="verified_merge_commit" and r["selected_source_rank"]==1
assert g.build(prep(),obs(),component_version="1.21.5.5.19.19")["branch_action_receipt_fingerprint"]==r["branch_action_receipt_fingerprint"]
for o,needle in [(obs(source="verified_candidate",rank=0),"observed_source_kind_mismatch"),(obs(rank=0),"observed_source_rank_mismatch"),(obs(base="9"*40,head="9"*40),"observed_base_sha_mismatch"),(obs(head="8"*40),"initial_head_must_equal_base_sha")]:
 try: g.build(prep(),o,component_version="1.21.5.5.19.19"); raise AssertionError
 except MergedLineageBranchActionReceiptError as e: assert needle in str(e)
bad=prep(); bad["selected_source_rank"]=0
try: g.build(bad,obs(),component_version="1.21.5.5.19.19"); raise AssertionError
except MergedLineageBranchActionReceiptError as e: assert "merged_lineage_next_step_fingerprint_mismatch" in str(e)
changed=dict(r); changed["selected_source_kind"]="verified_candidate"; assert "branch_action_receipt_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(r); false["files_modified"]=True; false.pop("branch_action_receipt_fingerprint"); false["branch_action_receipt_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "files_modified_must_be_false" in g.verify(false).reasons
promoted=dict(r); promoted["promotion_performed"]=True; promoted.pop("branch_action_receipt_fingerprint"); promoted["branch_action_receipt_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest(); assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({"exact_selected_parent_branch_creation_receipted":"pass","merged_lineage_source_identity_preserved":"pass","receipt_is_deterministic":"pass","source_downgrade_rejected":"pass","source_rank_downgrade_rejected":"pass","wrong_branch_base_rejected":"pass","moved_initial_head_rejected":"pass","tampered_preparation_rejected":"pass","receipt_tamper_detected":"pass","false_file_write_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
