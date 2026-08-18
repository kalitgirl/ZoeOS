import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_receipt_bound_file_write_preparation import MergedLineageReceiptBoundFileWritePreparation,MergedLineageReceiptBoundFileWritePreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="97ed06aafa6b70b545ba998fd4e5d774e212b02b"; BRANCH="agent/example"
def receipt(source="verified_merge_commit",rank=1):
 r={"schema_version":1,"component_version":"1.21.5.5.19.19","record_kind":"merged_lineage_branch_action_receipt","merged_lineage_next_step_fingerprint":"a"*64,"stable_parent_selection_fingerprint":"b"*64,"selected_parent_sha":PARENT,"selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":source=="verified_merge_commit","branch_name":BRANCH,"base_sha":PARENT,"initial_head_sha":PARENT,"action":"create_branch","success":True,"branch_creation_observed":True,"branch_started_at_selected_verified_parent":True,"selection_source_identity_preserved":True,"selection_revalidated_at_branch_boundary":True,"files_modified":False,"commits_created":False,"receipt_is_evidence_only":True,"repository_action_performed_by_component":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":"c"*64}; r["branch_action_receipt_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def writes(): return [{"path":"zoeos_integration/new_module.py","operation":"create","content_sha256":"1"*64},{"path":"tests/test_new_module.py","operation":"create","content_sha256":"2"*64}]
g=MergedLineageReceiptBoundFileWritePreparation(); p=g.build(receipt(),writes(),component_version="1.21.5.5.19.20")
assert g.verify(p).ok and p["selected_source_kind"]=="verified_merge_commit" and p["selected_source_rank"]==1 and p["selection_source_identity_preserved_through_write_preparation"] is True and p["files_modified"] is False
assert g.build(receipt(),writes(),component_version="1.21.5.5.19.20")["file_write_preparation_fingerprint"]==p["file_write_preparation_fingerprint"]
assert g.verify(g.build(receipt("verified_candidate",0),writes(),component_version="1.21.5.5.19.20")).ok
bad=receipt(); bad["selected_source_kind"]="verified_candidate"
try: g.build(bad,writes(),component_version="1.21.5.5.19.20"); raise AssertionError
except MergedLineageReceiptBoundFileWritePreparationError as e: assert "branch_action_receipt_fingerprint_mismatch" in str(e)
unsafe=writes(); unsafe[0]["path"]="zoeos_integration/../outside.py"
try: g.build(receipt(),unsafe,component_version="1.21.5.5.19.20"); raise AssertionError
except MergedLineageReceiptBoundFileWritePreparationError as e: assert "path_traversal_forbidden" in str(e)
update=writes(); update[0]["operation"]="update"
try: g.build(receipt(),update,component_version="1.21.5.5.19.20"); raise AssertionError
except MergedLineageReceiptBoundFileWritePreparationError as e: assert "only_create_operations_allowed" in str(e)
dup=writes(); dup[1]["path"]=dup[0]["path"]
try: g.build(receipt(),dup,component_version="1.21.5.5.19.20"); raise AssertionError
except MergedLineageReceiptBoundFileWritePreparationError as e: assert "duplicate_write_path" in str(e)
changed=dict(p); changed["selected_source_rank"]=0; assert "file_write_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["files_modified"]=True; false.pop("file_write_preparation_fingerprint"); false["file_write_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "files_modified_must_be_false" in g.verify(false).reasons
promoted=dict(p); promoted["promotion_performed"]=True; promoted.pop("file_write_preparation_fingerprint"); promoted["file_write_preparation_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest(); assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({"merged_lineage_branch_receipt_allows_bounded_write_plan":"pass","source_kind_and_rank_preserved_through_write_preparation":"pass","ordinary_verified_candidate_identity_still_supported":"pass","preparation_is_deterministic":"pass","tampered_branch_receipt_rejected":"pass","path_traversal_rejected":"pass","non_create_operation_rejected":"pass","duplicate_path_rejected":"pass","preparation_tamper_detected":"pass","false_file_write_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
