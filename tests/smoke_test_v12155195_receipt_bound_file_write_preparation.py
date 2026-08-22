import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.receipt_bound_file_write_preparation import ReceiptBoundFileWritePreparation,ReceiptBoundFileWritePreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="8af56c25d0296233c51c17cd3b959b8c318f858d"; BRANCH="agent/cognitive-v1-21-5-5-19-5-receipt-bound-file-write-preparation"
def receipt():
 r={"schema_version":1,"component_version":"1.21.5.5.19.4","record_kind":"selection_bound_branch_action_receipt","selection_bound_next_step_fingerprint":"a"*64,"stable_parent_selection_fingerprint":"b"*64,"selected_parent_sha":PARENT,"skipped_candidate_shas":[],"branch_name":BRANCH,"base_sha":PARENT,"initial_head_sha":PARENT,"action":"create_branch","success":True,"branch_creation_observed":True,"branch_started_at_selected_verified_parent":True,"skipped_candidates_remained_parent_ineligible":True,"files_modified":False,"commits_created":False,"receipt_is_evidence_only":True,"dedupe_key":"c"*64,"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
 r["branch_action_receipt_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
def writes(): return [{"path":"zoeos_integration/example_new_module.py","operation":"create","content_sha256":"1"*64},{"path":"tests/test_example_new_module.py","operation":"create","content_sha256":"2"*64}]
b=ReceiptBoundFileWritePreparation(); p=b.build(receipt(),writes(),component_version="1.21.5.5.19.5")
assert b.verify(p).ok and p["branch_base_sha"]==PARENT and p["write_count"]==2 and p["files_modified"] is False
p2=b.build(receipt(),writes(),component_version="1.21.5.5.19.5"); assert p2["file_write_preparation_fingerprint"]==p["file_write_preparation_fingerprint"]
bad=receipt(); bad["initial_head_sha"]="9"*40
try: b.build(bad,writes(),component_version="1.21.5.5.19.5"); raise AssertionError
except ReceiptBoundFileWritePreparationError as e: assert "branch_action_receipt_fingerprint_mismatch" in str(e)
unsafe=writes(); unsafe[0]["path"]="../outside.py"
try: b.build(receipt(),unsafe,component_version="1.21.5.5.19.5"); raise AssertionError
except ReceiptBoundFileWritePreparationError as e: assert "unsafe_write_path" in str(e)
traversal=writes(); traversal[0]["path"]="zoeos_integration/../outside.py"
try: b.build(receipt(),traversal,component_version="1.21.5.5.19.5"); raise AssertionError
except ReceiptBoundFileWritePreparationError as e: assert "path_traversal_forbidden" in str(e)
update=writes(); update[0]["operation"]="update"
try: b.build(receipt(),update,component_version="1.21.5.5.19.5"); raise AssertionError
except ReceiptBoundFileWritePreparationError as e: assert "only_create_operations_allowed" in str(e)
dup=writes(); dup[1]["path"]=dup[0]["path"]
try: b.build(receipt(),dup,component_version="1.21.5.5.19.5"); raise AssertionError
except ReceiptBoundFileWritePreparationError as e: assert "duplicate_write_path" in str(e)
bad_hash=writes(); bad_hash[0]["content_sha256"]="short"
try: b.build(receipt(),bad_hash,component_version="1.21.5.5.19.5"); raise AssertionError
except ReceiptBoundFileWritePreparationError as e: assert "content_sha256_required" in str(e)
changed=dict(p); changed["branch_base_sha"]="8"*40
assert "file_write_preparation_fingerprint_mismatch" in b.verify(changed).reasons
fw=dict(p); fw["files_modified"]=True; fw.pop("file_write_preparation_fingerprint"); fw["file_write_preparation_fingerprint"]=hashlib.sha256(c(fw)).hexdigest()
assert "files_modified_must_be_false" in b.verify(fw).reasons
fp=dict(p); fp["promotion_performed"]=True; fp.pop("file_write_preparation_fingerprint"); fp["file_write_preparation_fingerprint"]=hashlib.sha256(c(fp)).hexdigest()
assert "promotion_performed_must_be_false" in b.verify(fp).reasons
print(json.dumps({"verified_branch_receipt_allows_bounded_write_plan":"pass","preparation_is_deterministic":"pass","tampered_branch_receipt_rejected":"pass","unsafe_path_rejected":"pass","path_traversal_rejected":"pass","non_create_operation_rejected":"pass","duplicate_path_rejected":"pass","invalid_content_hash_rejected":"pass","preparation_tamper_detected":"pass","false_file_write_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
