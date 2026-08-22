import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.inherited_lineage_receipt_bound_file_write_preparation import InheritedLineageReceiptBoundFileWritePreparation as G,InheritedLineageReceiptBoundFileWritePreparationError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="ed571c855b4fbfe57a7efc65b9761300fab3c7ba"; BRANCH="agent/example"
def receipt(source="verified_merge_commit",inherited="verified_merge_commit"):
 i=inherited is not None; r={"schema_version":1,"component_version":"1.21.5.5.19.34","record_kind":"inherited_lineage_branch_action_receipt","inherited_lineage_next_step_fingerprint":"a"*64,"stable_parent_selection_fingerprint":"b"*64,"selected_parent_sha":PARENT,"selected_source_kind":source,"selected_source_rank":1 if source=="verified_merge_commit" else 0,"selected_has_inherited_lineage":i,"selected_inherited_source_kind":inherited,"selected_inherited_source_rank":None if inherited is None else (1 if inherited=="verified_merge_commit" else 0),"selected_inherited_source_identity_preserved":None if inherited is None else True,"current_source_identity_preserved_through_branch":True,"inherited_source_identity_preserved_through_branch":None if inherited is None else True,"branch_name":BRANCH,"base_sha":PARENT,"initial_head_sha":PARENT,"action":"create_branch","success":True,"branch_creation_observed":True,"branch_started_at_selected_verified_parent":True,"selection_revalidated_at_branch_boundary":True,"inherited_lineage_remained_integrity_only":True,"files_modified":False,"commits_created":False,"receipt_is_evidence_only":True,"repository_action_performed_by_component":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; r["branch_action_receipt_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def writes(): return [{"path":"zoeos_integration/new.py","operation":"create","content_sha256":"1"*64},{"path":"tests/test_new.py","operation":"create","content_sha256":"2"*64}]
g=G(); p=g.build(receipt(),writes(),component_version="1.21.5.5.19.35"); assert g.verify(p).ok and p["selected_inherited_source_kind"]=="verified_merge_commit" and p["files_modified"] is False
assert g.verify(g.build(receipt("verified_candidate",None),writes(),component_version="1.21.5.5.19.35")).ok
assert g.verify(g.build(receipt("verified_merge_commit","verified_candidate"),writes(),component_version="1.21.5.5.19.35")).ok
assert g.build(receipt(),writes(),component_version="1.21.5.5.19.35")["file_write_preparation_fingerprint"]==p["file_write_preparation_fingerprint"]
for mut,needle in [(lambda r:r.update(selected_source_rank=0),"branch_action_receipt_fingerprint_mismatch"),(lambda r:r.update(selected_inherited_source_rank=0),"branch_action_receipt_fingerprint_mismatch")]:
 r=receipt(); mut(r)
 try: g.build(r,writes(),component_version="1.21.5.5.19.35"); raise AssertionError
 except E as e: assert needle in str(e)
unsafe=writes(); unsafe[0]["path"]="zoeos_integration/../outside.py"
try: g.build(receipt(),unsafe,component_version="1.21.5.5.19.35"); raise AssertionError
except E as e: assert "path_traversal_forbidden" in str(e)
upd=writes(); upd[0]["operation"]="update"
try: g.build(receipt(),upd,component_version="1.21.5.5.19.35"); raise AssertionError
except E as e: assert "only_create_operations_allowed" in str(e)
dup=writes(); dup[1]["path"]=dup[0]["path"]
try: g.build(receipt(),dup,component_version="1.21.5.5.19.35"); raise AssertionError
except E as e: assert "duplicate_write_path" in str(e)
changed=dict(p); changed["selected_inherited_source_kind"]="verified_candidate"; assert "file_write_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["files_modified"]=True; false.pop("file_write_preparation_fingerprint"); false["file_write_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "files_modified_must_be_false" in g.verify(false).reasons
prom=dict(p); prom["promotion_performed"]=True; prom.pop("file_write_preparation_fingerprint"); prom["file_write_preparation_fingerprint"]=hashlib.sha256(c(prom)).hexdigest(); assert "promotion_performed_must_be_false" in g.verify(prom).reasons
print(json.dumps({"bounded_write_plan":"pass","current_source_preserved":"pass","inherited_merge_preserved":"pass","inherited_candidate_preserved":"pass","non_inherited_candidate_supported":"pass","deterministic":"pass","current_rank_tamper_rejected":"pass","inherited_rank_tamper_rejected":"pass","path_traversal_rejected":"pass","non_create_rejected":"pass","duplicate_path_rejected":"pass","prep_tamper_detected":"pass","false_write_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
