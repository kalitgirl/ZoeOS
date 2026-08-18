import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_hash_bound_create_executor import MergedLineageHashBoundCreateExecutor,MergedLineageHashBoundCreateExecutorError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
A="zoeos_integration/new_alpha.py"; B="tests/test_new_alpha.py"; CA=b"alpha\n"; CB=b"beta\n"
HA=hashlib.sha256(CA).hexdigest(); HB=hashlib.sha256(CB).hexdigest(); PARENT="2152a948cc54801ba91a674a92109d3e24c565e2"
def prep(source="verified_merge_commit",rank=1):
 p={"schema_version":1,"component_version":"1.21.5.5.19.20","record_kind":"merged_lineage_receipt_bound_file_write_preparation","branch_action_receipt_fingerprint":"a"*64,"merged_lineage_next_step_fingerprint":"b"*64,"stable_parent_selection_fingerprint":"c"*64,"branch_name":"agent/example","selected_parent_sha":PARENT,"branch_base_sha":PARENT,"initial_branch_head_sha":PARENT,"selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":source=="verified_merge_commit","selection_source_identity_preserved_through_write_preparation":True,"branch_receipt_revalidation_required":True,"write_count":2,"writes":[{"path":A,"operation":"create","content_sha256":HA},{"path":B,"operation":"create","content_sha256":HB}],"create_only":True,"allowed_path_prefixes":["zoeos_integration/","tests/"],"content_hash_binding_required":True,"preparation_only":True,"files_modified":False,"repository_action_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":"d"*64}
 p["file_write_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p

e=MergedLineageHashBoundCreateExecutor()
with tempfile.TemporaryDirectory() as td:
 r=e.execute(prep(),{A:CA,B:CB},td,component_version="1.21.5.5.19.21")
 assert e.verify_receipt(r).ok
 assert r["selected_source_kind"]=="verified_merge_commit" and r["selected_source_rank"]==1
 assert r["selection_source_identity_preserved_through_execution"] is True
 assert (Path(td)/A).read_bytes()==CA and (Path(td)/B).read_bytes()==CB
with tempfile.TemporaryDirectory() as td:
 r=e.execute(prep("verified_candidate",0),{A:CA,B:CB},td,component_version="1.21.5.5.19.21")
 assert e.verify_receipt(r).ok and r["merged_lineage_choice_preserved"] is False
bad=prep(); bad["selected_source_rank"]=0
with tempfile.TemporaryDirectory() as td:
 try: e.execute(bad,{A:CA,B:CB},td,component_version="1.21.5.5.19.21"); raise AssertionError
 except MergedLineageHashBoundCreateExecutorError as x: assert "file_write_preparation_fingerprint_mismatch" in str(x)
with tempfile.TemporaryDirectory() as td:
 try: e.execute(prep(),{A:b"wrong",B:CB},td,component_version="1.21.5.5.19.21"); raise AssertionError
 except MergedLineageHashBoundCreateExecutorError as x: assert "content_hash_mismatch" in str(x)
with tempfile.TemporaryDirectory() as td:
 (Path(td)/A).parent.mkdir(parents=True); (Path(td)/A).write_bytes(b"existing")
 try: e.execute(prep(),{A:CA,B:CB},td,component_version="1.21.5.5.19.21"); raise AssertionError
 except MergedLineageHashBoundCreateExecutorError as x: assert "target_already_exists" in str(x)
 assert (Path(td)/A).read_bytes()==b"existing" and not (Path(td)/B).exists()
with tempfile.TemporaryDirectory() as td:
 try: e.execute(prep(),{A:CA},td,component_version="1.21.5.5.19.21"); raise AssertionError
 except MergedLineageHashBoundCreateExecutorError as x: assert "content_path_set_mismatch" in str(x)
with tempfile.TemporaryDirectory() as td:
 r=e.execute(prep(),{A:CA,B:CB},td,component_version="1.21.5.5.19.21")
changed=dict(r); changed["selected_source_kind"]="verified_candidate"
assert "file_write_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons
false=dict(r); false["commit_created"]=True; false.pop("file_write_execution_fingerprint"); false["file_write_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "commit_created_must_be_false" in e.verify_receipt(false).reasons
promoted=dict(r); promoted["promotion_performed"]=True; promoted.pop("file_write_execution_fingerprint"); promoted["file_write_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(promoted).reasons
print(json.dumps({"merged_lineage_identity_preserved_through_real_file_write":"pass","verified_candidate_identity_remains_supported":"pass","tampered_source_rank_preparation_rejected":"pass","wrong_content_hash_rejected_before_write":"pass","existing_target_not_overwritten":"pass","incomplete_content_set_rejected":"pass","execution_receipt_tamper_detected":"pass","false_commit_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
