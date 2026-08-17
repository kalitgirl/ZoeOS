import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.staging_bound_commit_executor import (
    StagingBoundCommitExecutor,
    StagingBoundCommitExecutorError,
)

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
    p=subprocess.run(["git",*args],cwd=repo,capture_output=True,text=True)
    assert p.returncode==0,(args,p.stderr)
    return p.stdout.strip()

A="zoeos_integration/new_alpha.py"
B="tests/test_new_alpha.py"
CA=b"alpha\n"
CB=b"beta\n"
HA=hashlib.sha256(CA).hexdigest()
HB=hashlib.sha256(CB).hexdigest()

def init_repo():
    td=tempfile.TemporaryDirectory()
    repo=Path(td.name)
    run(repo,"init")
    run(repo,"config","user.name","Test User")
    run(repo,"config","user.email","test@example.invalid")
    (repo/"README.md").write_text("base\n")
    run(repo,"add","README.md")
    run(repo,"commit","-m","base")
    (repo/A).parent.mkdir(parents=True)
    (repo/B).parent.mkdir(parents=True)
    (repo/A).write_bytes(CA)
    (repo/B).write_bytes(CB)
    run(repo,"add","--",A,B)
    return td,repo

def receipt():
    r={
        "schema_version":1,
        "component_version":"1.21.5.5.19.8",
        "record_kind":"exact_set_staging_execution_receipt",
        "commit_preparation_fingerprint":"a"*64,
        "branch_name":"agent/example",
        "selected_parent_sha":"fdbd9da245a980a8d884d4a03ef9b68ec7f37d0d",
        "staged_count":2,
        "staged_paths":[A,B],
        "staged_hashes":{A:HA,B:HB},
        "index_was_clean_before_staging":True,
        "working_tree_hashes_verified_before_staging":True,
        "exact_path_set_staged":True,
        "staged_blob_hashes_verified":True,
        "commit_created":False,
        "push_performed":False,
        "merge_performed":False,
        "promotion_performed":False,
    }
    r["staging_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
    return r

e=StagingBoundCommitExecutor()

td,repo=init_repo()
try:
    out=e.execute(receipt(),repo,commit_message="add staging-bound commit executor",component_version="1.21.5.5.19.9")
    assert e.verify_receipt(out).ok
    assert out["commit_created"] is True
    assert sorted(out["committed_paths"])==sorted([A,B])
    assert run(repo,"diff","--cached","--name-only")==""
finally:
    td.cleanup()

td,repo=init_repo()
try:
    (repo/"extra.txt").write_text("extra\n")
    run(repo,"add","extra.txt")
    try:
        e.execute(receipt(),repo,commit_message="x",component_version="1.21.5.5.19.9")
        raise AssertionError("extra staged path accepted")
    except StagingBoundCommitExecutorError as exc:
        assert "staged_path_set_mismatch" in str(exc)
finally:
    td.cleanup()

td,repo=init_repo()
try:
    (repo/A).write_text("changed\n")
    run(repo,"add",A)
    try:
        e.execute(receipt(),repo,commit_message="x",component_version="1.21.5.5.19.9")
        raise AssertionError("hash drift accepted")
    except StagingBoundCommitExecutorError as exc:
        assert "staged_blob_hash_mismatch" in str(exc)
finally:
    td.cleanup()

bad=receipt(); bad["push_performed"]=True
td,repo=init_repo()
try:
    try:
        e.execute(bad,repo,commit_message="x",component_version="1.21.5.5.19.9")
        raise AssertionError("tampered receipt accepted")
    except StagingBoundCommitExecutorError as exc:
        assert "staging_execution_fingerprint_mismatch" in str(exc)
finally:
    td.cleanup()

with tempfile.TemporaryDirectory() as td:
    try:
        e.execute(receipt(),td,commit_message="x",component_version="1.21.5.5.19.9")
        raise AssertionError("non-repo accepted")
    except StagingBoundCommitExecutorError as exc:
        assert "git_repository_required" in str(exc)

td,repo=init_repo()
try:
    out=e.execute(receipt(),repo,commit_message="add staging-bound commit executor",component_version="1.21.5.5.19.9")
finally:
    td.cleanup()

changed=dict(out); changed["push_performed"]=True
assert "commit_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons

false=dict(out); false["push_performed"]=True
false.pop("commit_execution_fingerprint")
false["commit_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "push_performed_must_be_false" in e.verify_receipt(false).reasons

promoted=dict(out); promoted["promotion_performed"]=True
promoted.pop("commit_execution_fingerprint")
promoted["commit_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(promoted).reasons

print(json.dumps({
    "exact_staged_set_committed":"pass",
    "committed_path_set_verified":"pass",
    "index_clean_after_commit":"pass",
    "extra_staged_path_rejected":"pass",
    "staged_hash_drift_rejected":"pass",
    "tampered_staging_receipt_rejected":"pass",
    "non_repository_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "false_push_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
