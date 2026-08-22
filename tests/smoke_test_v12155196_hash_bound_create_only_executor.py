import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.hash_bound_create_only_executor import HashBoundCreateOnlyExecutor,HashBoundCreateOnlyExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
CONTENT_A=b"alpha\n"; CONTENT_B=b"beta\n"
PATH_A="zoeos_integration/new_alpha.py"; PATH_B="tests/test_new_alpha.py"
def prep():
    p={"schema_version":1,"component_version":"1.21.5.5.19.5","record_kind":"receipt_bound_file_write_preparation",
       "branch_action_receipt_fingerprint":"a"*64,"branch_name":"agent/example",
       "selected_parent_sha":"5ac061b2ec5f9ba5ac16772644223edc1d99ac55",
       "branch_base_sha":"5ac061b2ec5f9ba5ac16772644223edc1d99ac55",
       "initial_branch_head_sha":"5ac061b2ec5f9ba5ac16772644223edc1d99ac55",
       "write_count":2,
       "writes":[{"path":PATH_A,"operation":"create","content_sha256":hashlib.sha256(CONTENT_A).hexdigest()},
                 {"path":PATH_B,"operation":"create","content_sha256":hashlib.sha256(CONTENT_B).hexdigest()}],
       "create_only":True,"allowed_path_prefixes":["zoeos_integration/","tests/"],
       "content_hash_binding_required":True,"branch_receipt_revalidation_required":True,"preparation_only":True,
       "files_modified":False,"repository_action_performed":False,"commit_created":False,
       "push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":"b"*64}
    p["file_write_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
e=HashBoundCreateOnlyExecutor()
with tempfile.TemporaryDirectory() as td:
    r=e.execute(prep(),{PATH_A:CONTENT_A,PATH_B:CONTENT_B},td,component_version="1.21.5.5.19.6")
    assert e.verify_receipt(r).ok
    assert (Path(td)/PATH_A).read_bytes()==CONTENT_A and (Path(td)/PATH_B).read_bytes()==CONTENT_B
    assert r["write_count"]==2 and r["git_command_executed"] is False
with tempfile.TemporaryDirectory() as td:
    (Path(td)/PATH_A).parent.mkdir(parents=True); (Path(td)/PATH_A).write_bytes(b"existing")
    try: e.execute(prep(),{PATH_A:CONTENT_A,PATH_B:CONTENT_B},td,component_version="1.21.5.5.19.6"); raise AssertionError
    except HashBoundCreateOnlyExecutorError as x: assert "target_already_exists" in str(x)
    assert (Path(td)/PATH_A).read_bytes()==b"existing" and not (Path(td)/PATH_B).exists()
with tempfile.TemporaryDirectory() as td:
    try: e.execute(prep(),{PATH_A:b"wrong",PATH_B:CONTENT_B},td,component_version="1.21.5.5.19.6"); raise AssertionError
    except HashBoundCreateOnlyExecutorError as x: assert "content_hash_mismatch" in str(x)
    assert not (Path(td)/PATH_A).exists() and not (Path(td)/PATH_B).exists()
with tempfile.TemporaryDirectory() as td:
    try: e.execute(prep(),{PATH_A:CONTENT_A},td,component_version="1.21.5.5.19.6"); raise AssertionError
    except HashBoundCreateOnlyExecutorError as x: assert "content_path_set_mismatch" in str(x)
bad=prep(); bad["writes"][0]["path"]="../outside.py"
try: e.execute(bad,{PATH_A:CONTENT_A,PATH_B:CONTENT_B},"/tmp",component_version="1.21.5.5.19.6"); raise AssertionError
except HashBoundCreateOnlyExecutorError as x: assert "file_write_preparation_fingerprint_mismatch" in str(x)
changed=dict(r); changed["commit_created"]=True
assert "file_write_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons
false=dict(r); false["push_performed"]=True; false.pop("file_write_execution_fingerprint"); false["file_write_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "push_performed_must_be_false" in e.verify_receipt(false).reasons
promoted=dict(r); promoted["promotion_performed"]=True; promoted.pop("file_write_execution_fingerprint"); promoted["file_write_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(promoted).reasons
print(json.dumps({"exact_hash_bound_files_created":"pass","post_write_hashes_verified":"pass","existing_target_not_overwritten":"pass",
"wrong_content_hash_rejected_before_write":"pass","incomplete_content_set_rejected":"pass","tampered_preparation_rejected":"pass",
"receipt_tamper_detected":"pass","false_push_claim_rejected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
