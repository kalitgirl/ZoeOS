import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.exact_set_staging_executor import ExactSetStagingExecutor,ExactSetStagingExecutorError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
A="zoeos_integration/new_alpha.py"; B="tests/test_new_alpha.py"
RA=b"alpha\n"; RB=b"beta\n"
HA=hashlib.sha256(RA).hexdigest(); HB=hashlib.sha256(RB).hexdigest()

def prep():
    p={"schema_version":1,"component_version":"1.21.5.5.19.7","record_kind":"execution_bound_commit_preparation",
       "file_write_execution_fingerprint":"a"*64,"file_write_preparation_fingerprint":"b"*64,
       "branch_action_receipt_fingerprint":"c"*64,"branch_name":"agent/example",
       "selected_parent_sha":"e753aadb0ee910ed36afbee42f00ffdfef77063b","observed_change_count":2,
       "observed_changes":[{"path":A,"status":"added","sha256":HA},{"path":B,"status":"added","sha256":HB}],
       "commit_message":"prepare exact staging","changed_files_exactly_match_execution_receipt":True,
       "changed_hashes_exactly_match_execution_receipt":True,"added_only":True,"staging_permitted_next":True,
       "staging_performed":False,"commit_created":False,"repository_action_performed":False,
       "push_performed":False,"merge_performed":False,"promotion_performed":False,"preparation_only":True}
    p["commit_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p

def init_repo(root):
    subprocess.run(["git","-C",str(root),"init","-q"],check=True)
    subprocess.run(["git","-C",str(root),"config","user.email","zoeos@example.invalid"],check=True)
    subprocess.run(["git","-C",str(root),"config","user.name","ZoeOS Test"],check=True)
    (root/"README.md").write_text("base\n")
    subprocess.run(["git","-C",str(root),"add","README.md"],check=True)
    subprocess.run(["git","-C",str(root),"commit","-qm","base"],check=True)
    (root/A).parent.mkdir(parents=True,exist_ok=True); (root/B).parent.mkdir(parents=True,exist_ok=True)
    (root/A).write_bytes(RA); (root/B).write_bytes(RB)

x=ExactSetStagingExecutor()
with tempfile.TemporaryDirectory() as td:
    root=Path(td); init_repo(root)
    receipt=x.execute(prep(),root,component_version="1.21.5.5.19.8")
    assert x.verify_receipt(receipt).ok
    assert set(receipt["staged_paths"])=={A,B}
    assert receipt["commit_created"] is False
    status=subprocess.run(["git","-C",str(root),"diff","--cached","--name-only"],capture_output=True,text=True,check=True).stdout.split()
    assert set(status)=={A,B}

with tempfile.TemporaryDirectory() as td:
    root=Path(td); init_repo(root)
    (root/A).write_bytes(b"tampered\n")
    try:
        x.execute(prep(),root,component_version="1.21.5.5.19.8"); raise AssertionError
    except ExactSetStagingExecutorError as e:
        assert "working_tree_hash_mismatch" in str(e)
    assert subprocess.run(["git","-C",str(root),"diff","--cached","--name-only"],capture_output=True,text=True,check=True).stdout.strip()==""

with tempfile.TemporaryDirectory() as td:
    root=Path(td); init_repo(root)
    extra=root/"tests/extra.py"; extra.write_text("extra\n")
    receipt=x.execute(prep(),root,component_version="1.21.5.5.19.8")
    staged=subprocess.run(["git","-C",str(root),"diff","--cached","--name-only"],capture_output=True,text=True,check=True).stdout.split()
    assert set(staged)=={A,B}
    assert extra.exists()

with tempfile.TemporaryDirectory() as td:
    root=Path(td); init_repo(root)
    subprocess.run(["git","-C",str(root),"add",A],check=True)
    try:
        x.execute(prep(),root,component_version="1.21.5.5.19.8"); raise AssertionError
    except ExactSetStagingExecutorError as e:
        assert "index_must_be_clean_before_staging" in str(e)

bad=prep(); bad["observed_changes"][0]["sha256"]="9"*64
try:
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); init_repo(root)
        x.execute(bad,root,component_version="1.21.5.5.19.8")
    raise AssertionError
except ExactSetStagingExecutorError as e:
    assert "commit_preparation_fingerprint_mismatch" in str(e)

with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    try:
        x.execute(prep(),root,component_version="1.21.5.5.19.8"); raise AssertionError
    except ExactSetStagingExecutorError as e:
        assert "git_command_failed" in str(e) or "workspace_must_be_git_repository" in str(e)

changed=dict(receipt); changed["commit_created"]=True
assert "staging_execution_fingerprint_mismatch" in x.verify_receipt(changed).reasons
false=dict(receipt); false["push_performed"]=True; false.pop("staging_execution_fingerprint"); false["staging_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "push_performed_must_be_false" in x.verify_receipt(false).reasons
promoted=dict(receipt); promoted["promotion_performed"]=True; promoted.pop("staging_execution_fingerprint"); promoted["staging_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in x.verify_receipt(promoted).reasons

print(json.dumps({
"exact_authorized_files_staged":"pass",
"staged_blob_hashes_match_preparation":"pass",
"working_tree_hash_drift_rejected":"pass",
"extra_untracked_file_not_staged":"pass",
"dirty_index_rejected":"pass",
"tampered_preparation_rejected":"pass",
"non_git_workspace_rejected":"pass",
"receipt_tamper_detected":"pass",
"false_push_claim_rejected":"pass",
"false_promotion_claim_rejected":"pass"
},indent=2))
