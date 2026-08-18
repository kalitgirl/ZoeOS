import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.merged_lineage_exact_sha_non_force_push_executor import (
    MergedLineageExactShaNonForcePushExecutor,
    MergedLineageExactShaNonForcePushExecutorError,
)

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def run(cwd,*args):
    p=subprocess.run(["git",*args],cwd=str(cwd),capture_output=True,text=True)
    assert p.returncode==0,(args,p.stderr)
    return p.stdout.strip()

BRANCH="agent/test"

def make_env():
    td=tempfile.TemporaryDirectory()
    root=Path(td.name)
    remote=root/"remote.git"
    work=root/"work"
    run(root,"init","--bare",str(remote))
    run(root,"clone",str(remote),str(work))
    run(work,"config","user.name","Test User")
    run(work,"config","user.email","test@example.invalid")
    run(work,"checkout","-b",BRANCH)
    (work/"README.md").write_text("base\n")
    run(work,"add","README.md")
    run(work,"commit","-m","base")
    run(work,"push","-u","origin",BRANCH)
    parent=run(work,"rev-parse","HEAD")
    (work/"next.txt").write_text("next\n")
    run(work,"add","next.txt")
    run(work,"commit","-m","next")
    head=run(work,"rev-parse","HEAD")
    return td,root,remote,work,parent,head

def prep(commit,source="verified_merge_commit",rank=1):
    p={
        "schema_version":1,
        "component_version":"1.21.5.5.19.25",
        "record_kind":"merged_lineage_commit_verification_push_preparation",
        "commit_execution_fingerprint":"a"*64,
        "commit_sha":commit,
        "parent_commit_sha":"b"*40,
        "branch_name":BRANCH,
        "selected_parent_sha":"3e1b32058914163c2f00f6821c3b7a1b99f54144",
        "selected_source_kind":source,
        "selected_source_rank":rank,
        "merged_lineage_choice_preserved":source=="verified_merge_commit",
        "selection_source_identity_preserved_through_push_preparation":True,
        "validation_candidate_sha":commit,
        "validation_status":"completed",
        "validation_conclusion":"success",
        "validation_run":32146125213,
        "validation_number":229,
        "exact_commit_validation_verified":True,
        "remote_name":"origin",
        "target_branch":BRANCH,
        "push_permitted_next":True,
        "push_requires_exact_commit_sha":True,
        "push_requires_no_force":True,
        "preparation_only":True,
        "repository_action_performed":False,
        "push_performed":False,
        "merge_performed":False,
        "promotion_performed":False,
    }
    p["push_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p

e=MergedLineageExactShaNonForcePushExecutor()

td,root,remote,work,parent,head=make_env()
try:
    r=e.execute(prep(head),work,component_version="1.21.5.5.19.26")
    assert e.verify_receipt(r).ok
    assert r["remote_head_before_push"]==parent
    assert r["remote_head_after_push"]==head
    assert r["selected_source_kind"]=="verified_merge_commit"
    assert r["selected_source_rank"]==1
    assert r["selection_source_identity_preserved_through_push"] is True
finally:
    td.cleanup()

td,root,remote,work,parent,head=make_env()
try:
    r=e.execute(prep(head,"verified_candidate",0),work,component_version="1.21.5.5.19.26")
    assert e.verify_receipt(r).ok
finally:
    td.cleanup()

td,root,remote,work,parent,head=make_env()
try:
    run(work,"checkout","HEAD~1")
    try:
        e.execute(prep(head),work,component_version="1.21.5.5.19.26")
        raise AssertionError
    except MergedLineageExactShaNonForcePushExecutorError as exc:
        assert "local_head_mismatch" in str(exc)
finally:
    td.cleanup()

td,root,remote,work,parent,head=make_env()
try:
    other=root/"other"
    run(root,"clone",str(remote),str(other))
    run(other,"config","user.name","Other")
    run(other,"config","user.email","other@example.invalid")
    run(other,"checkout",BRANCH)
    (other/"remote.txt").write_text("remote advance\n")
    run(other,"add","remote.txt")
    run(other,"commit","-m","remote advance")
    run(other,"push","origin",BRANCH)
    try:
        e.execute(prep(head),work,component_version="1.21.5.5.19.26")
        raise AssertionError
    except MergedLineageExactShaNonForcePushExecutorError as exc:
        assert "remote_branch_advanced_or_diverged" in str(exc)
finally:
    td.cleanup()

td,root,remote,work,parent,head=make_env()
try:
    run(work,"checkout","-b","other")
    try:
        e.execute(prep(head),work,component_version="1.21.5.5.19.26")
        raise AssertionError
    except MergedLineageExactShaNonForcePushExecutorError as exc:
        assert "local_branch_mismatch" in str(exc)
finally:
    td.cleanup()

td,root,remote,work,parent,head=make_env()
try:
    bad=prep(head)
    bad["selected_source_rank"]=0
    try:
        e.execute(bad,work,component_version="1.21.5.5.19.26")
        raise AssertionError
    except MergedLineageExactShaNonForcePushExecutorError as exc:
        assert "push_preparation_fingerprint_mismatch" in str(exc)
finally:
    td.cleanup()

td,root,remote,work,parent,head=make_env()
try:
    r=e.execute(prep(head),work,component_version="1.21.5.5.19.26")
finally:
    td.cleanup()

changed=dict(r); changed["selected_source_rank"]=0
assert "push_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons

false=dict(r); false["force_push_performed"]=True
false.pop("push_execution_fingerprint")
false["push_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "force_push_performed_must_be_false" in e.verify_receipt(false).reasons

promoted=dict(r); promoted["promotion_performed"]=True
promoted.pop("push_execution_fingerprint")
promoted["push_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(promoted).reasons

print(json.dumps({
    "exact_validated_sha_non_force_push_succeeds":"pass",
    "merged_lineage_source_identity_preserved_through_push":"pass",
    "ordinary_verified_candidate_identity_supported":"pass",
    "local_head_drift_rejected":"pass",
    "remote_advance_or_divergence_rejected":"pass",
    "wrong_local_branch_rejected":"pass",
    "lineage_rank_tamper_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "false_force_push_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
