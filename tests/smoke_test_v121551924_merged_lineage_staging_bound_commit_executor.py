import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.merged_lineage_staging_bound_commit_executor import MergedLineageStagingBoundCommitExecutor,MergedLineageStagingBoundCommitExecutorError
def c(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True);assert p.returncode==0,(args,p.stderr);return p.stdout.strip()
A="zoeos_integration/a.py";B="tests/test_a.py";CA=b"alpha\n";CB=b"beta\n";HA=hashlib.sha256(CA).hexdigest();HB=hashlib.sha256(CB).hexdigest()
def init_repo():
 td=tempfile.TemporaryDirectory();repo=Path(td.name);run(repo,"init");run(repo,"config","user.name","Test");run(repo,"config","user.email","test@example.invalid");(repo/"README.md").write_text("base\n");run(repo,"add","README.md");run(repo,"commit","-m","base");(repo/A).parent.mkdir(parents=True);(repo/B).parent.mkdir(parents=True);(repo/A).write_bytes(CA);(repo/B).write_bytes(CB);run(repo,"add","--",A,B);return td,repo
def receipt(src="verified_merge_commit",rank=1):
 r={"schema_version":1,"component_version":"1.21.5.5.19.23","commit_preparation_fingerprint":"a"*64,"file_write_execution_fingerprint":"b"*64,"branch_name":"agent/example","selected_parent_sha":"11baef6cfa9814d811c5025023afcf83449873d8","selected_source_kind":src,"selected_source_rank":rank,"merged_lineage_choice_preserved":src=="verified_merge_commit","selection_source_identity_preserved_through_staging":True,"staged_count":2,"staged_paths":[A,B],"staged_hashes":{A:HA,B:HB},"index_was_clean_before_staging":True,"working_tree_hashes_verified_before_staging":True,"exact_path_set_staged":True,"staged_blob_hashes_verified":True,"staging_performed":True,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False};r["staging_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest();return r
e=MergedLineageStagingBoundCommitExecutor(); results={}
td,repo=init_repo();out=e.execute(receipt(),repo,commit_message="merged lineage commit",component_version="1.21.5.5.19.24");assert e.verify_receipt(out).ok and out["selected_source_rank"]==1 and out["push_performed"] is False;td.cleanup();results["exact_staged_set_committed"]="pass";results["merged_lineage_preserved"]="pass"
td,repo=init_repo();out=e.execute(receipt("verified_candidate",0),repo,commit_message="candidate commit",component_version="1.21.5.5.19.24");assert e.verify_receipt(out).ok;td.cleanup();results["verified_candidate_supported"]="pass"
td,repo=init_repo();(repo/"extra.txt").write_text("x");run(repo,"add","extra.txt")
try:e.execute(receipt(),repo,commit_message="x",component_version="1.21.5.5.19.24");raise AssertionError
except MergedLineageStagingBoundCommitExecutorError as x:assert "staged_path_set_mismatch" in str(x)
td.cleanup();results["extra_staged_path_rejected"]="pass"
td,repo=init_repo();(repo/A).write_text("drift\n");run(repo,"add",A)
try:e.execute(receipt(),repo,commit_message="x",component_version="1.21.5.5.19.24");raise AssertionError
except MergedLineageStagingBoundCommitExecutorError as x:assert "staged_blob_hash_mismatch" in str(x)
td.cleanup();results["staged_hash_drift_rejected"]="pass"
td,repo=init_repo();bad=receipt();bad["selected_source_rank"]=0
try:e.execute(bad,repo,commit_message="x",component_version="1.21.5.5.19.24");raise AssertionError
except MergedLineageStagingBoundCommitExecutorError as x:assert "staging_execution_fingerprint_mismatch" in str(x)
td.cleanup();results["lineage_tamper_rejected"]="pass"
with tempfile.TemporaryDirectory() as td:
 try:e.execute(receipt(),td,commit_message="x",component_version="1.21.5.5.19.24");raise AssertionError
 except MergedLineageStagingBoundCommitExecutorError as x:assert "git_repository_required" in str(x)
results["non_repository_rejected"]="pass"
changed=dict(out);changed["push_performed"]=True;assert "commit_execution_fingerprint_mismatch" in e.verify_receipt(changed).reasons;results["receipt_tamper_detected"]="pass"
false=dict(out);false["push_performed"]=True;false.pop("commit_execution_fingerprint");false["commit_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest();assert "push_performed_must_be_false" in e.verify_receipt(false).reasons;results["false_push_claim_rejected"]="pass"
prom=dict(out);prom["promotion_performed"]=True;prom.pop("commit_execution_fingerprint");prom["commit_execution_fingerprint"]=hashlib.sha256(c(prom)).hexdigest();assert "promotion_performed_must_be_false" in e.verify_receipt(prom).reasons;results["false_promotion_claim_rejected"]="pass"
print(json.dumps(results,indent=2))
