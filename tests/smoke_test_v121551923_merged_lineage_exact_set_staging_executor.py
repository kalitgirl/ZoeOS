import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.merged_lineage_exact_set_staging_executor import (
    MergedLineageExactSetStagingExecutor,
    MergedLineageExactSetStagingExecutorError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def run(repo,*args):
    p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True)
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
    return td,repo

def prep(source="verified_merge_commit",rank=1):
    p={
        "schema_version":1,
        "component_version":"1.21.5.5.19.22",
        "record_kind":"merged_lineage_execution_bound_commit_preparation",
        "file_write_execution_fingerprint":"a"*64,
        "file_write_preparation_fingerprint":"b"*64,
        "branch_action_receipt_fingerprint":"c"*64,
        "branch_name":"agent/example",
        "selected_parent_sha":"986abc0026fc702963bee03cc7298cb4b7488d98",
        "selected_source_kind":source,
        "selected_source_rank":rank,
        "merged_lineage_choice_preserved":source=="verified_merge_commit",
        "selection_source_identity_preserved_through_commit_preparation":True,
        "observed_change_count":2,
        "observed_changes":[
            {"path":A,"status":"added","sha256":HA},
            {"path":B,"status":"added","sha256":HB},
        ],
        "commit_message":"add merged-lineage staging",
        "changed_files_exactly_match_execution_receipt":True,
        "changed_hashes_exactly_match_execution_receipt":True,
        "added_only":True,
        "staging_permitted_next":True,
        "staging_performed":False,
        "commit_created":False,
        "repository_action_performed":False,
        "push_performed":False,
        "merge_performed":False,
        "promotion_performed":False,
        "preparation_only":True,
    }
    p["commit_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p

e=MergedLineageExactSetStagingExecutor()

td,repo=init_repo()
try:
    r=e.execute(prep(),repo,component_version="1.21.5.5.19.23")
    assert e.verify_receipt(r).ok
    assert r["selected_source_kind"]=="verified_merge_commit"
    assert r["selected_source_rank"]==1
    assert r["staging_performed"] is True
    assert r["commit_created"] is False
    assert sorted(run(repo,"diff","--cached","--name-only").splitlines())==sorted([A,B])
finally:
    td.cleanup()

# Ordinary verified-candidate source remains supported.
td,repo=init_repo()
try:
    r2=e.execute(prep("verified_candidate",0),repo,component_version="1.21.5.5.19.23")
    assert e.verify_receipt(r2).ok
    assert r2["selected_source_rank"]==0
finally:
    td.cleanup()

# Dirty index rejected before changing it further.
td,repo=init_repo()
try:
    (repo/"README.md").write_text("changed\n")
    run(repo,"add","README.md")
    try:
        e.execute(prep(),repo,component_version="1.21.5.5.19.23")
        raise AssertionError
    except MergedLineageExactSetStagingExecutorError as exc:
        assert "index_must_be_clean_before_staging" in str(exc)
finally:
    td.cleanup()

# Working tree hash drift rejected.
td,repo=init_repo()
try:
    (repo/A).write_text("drift\n")
    try:
        e.execute(prep(),repo,component_version="1.21.5.5.19.23")
        raise AssertionError
    except MergedLineageExactSetStagingExecutorError as exc:
        assert "working_tree_hash_mismatch" in str(exc)
finally:
    td.cleanup()

# Tampered lineage rank rejected by preparation fingerprint.
td,repo=init_repo()
try:
    bad=prep()
    bad["selected_source_rank"]=0
    try:
        e.execute(bad,repo,component_version="1.21.5.5.19.23")
        raise AssertionError
    except MergedLineageExactSetStagingExecutorError as exc:
        assert "commit_preparation_fingerprint_mismatch" in str(exc)
finally:
    td.cleanup()

# Non-repository rejected.
with tempfile.TemporaryDirectory() as td:
    try:
        e.execute(prep(),td,component_version="1.21.5.5.19.23")
        raise AssertionError
    except MergedLineageExactSetStagingExecutorError as exc:
        assert "git_repository_required" in str(exc)

# Receipt tamper and false downstream actions fail closed.
td,repo=init_repo()
try:
    receipt=e.execute(prep(),repo,component_version="1.21.5.5.19.23")
finally:
    td.cleanup()

changed=dict(receipt)
changed["selected_source_rank"]=0
assert "staging_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons

false=dict(receipt)
false["commit_created"]=True
false.pop("staging_execution_fingerprint")
false["staging_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "commit_created_must_be_false" in e.verify_receipt(false).reasons

promoted=dict(receipt)
promoted["promotion_performed"]=True
promoted.pop("staging_execution_fingerprint")
promoted["staging_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(promoted).reasons

print(json.dumps({
    "exact_authorized_set_staged":"pass",
    "merged_lineage_source_identity_preserved":"pass",
    "ordinary_verified_candidate_identity_supported":"pass",
    "dirty_index_rejected":"pass",
    "working_tree_hash_drift_rejected":"pass",
    "lineage_rank_tamper_rejected":"pass",
    "non_repository_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "false_commit_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
