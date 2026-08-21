import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.readiness_only_local_commit_executor import ReadinessOnlyLocalCommitExecutor,ReadinessOnlyLocalCommitExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base")
 for p,v in FILES.items(): t=repo/p; t.parent.mkdir(parents=True,exist_ok=True); t.write_text(v)
 run(repo,"add","--",*sorted(FILES)); return td,repo
def readiness():
 h={p:hashlib.sha256(v.encode()).hexdigest() for p,v in FILES.items()}
 d={"schema_version":1,"component_version":"1.21.5.5.19.55.12.3","record_kind":"zoeos_verified_commit_execution_readiness","source_commit_preparation_fingerprint":"a"*64,"candidate_id":"small","exact_staged_file_count":2,"exact_staged_paths":sorted(FILES),"exact_staged_hashes":h,"verified_test_count":2,"verified_test_evidence":[{"test_name":"integrity","status":"completed","conclusion":"success","evidence_sha256":"1"*64},{"test_name":"smoke","status":"completed","conclusion":"success","evidence_sha256":"2"*64}],"required_test_set_exact":True,"all_required_tests_completed":True,"all_required_tests_successful":True,"all_test_evidence_hashes_valid":True,"rollback_plan":"git reset --soft HEAD^","commit_scope":"local_only","local_commit_execution_permitted_next":True,"readiness_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 d["commit_execution_readiness_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
g=ReadinessOnlyLocalCommitExecutor()
td,repo=init_repo()
try:
 r=g.execute(readiness(),repo,commit_message="evolution: readiness-only commit",component_version="1.21.5.5.19.55.12.4"); assert g.verify_receipt(r).ok and r["test_evidence_required_for_commit"] is True and r["push_performed"] is False
finally: td.cleanup()
for mode,needle in [("test","test_not_successful"),("path","staged_path_set_mismatch"),("hash","staged_blob_hash_mismatch"),("tracked","unstaged_tracked_drift_rejected"),("untracked","unexpected_untracked_files_rejected")]:
 td,repo=init_repo()
 try:
  d=readiness()
  if mode=="test": d["verified_test_evidence"][0]["conclusion"]="failure"; d.pop("commit_execution_readiness_fingerprint"); d["commit_execution_readiness_fingerprint"]=hashlib.sha256(c(d)).hexdigest()
  elif mode=="path": run(repo,"reset","HEAD","tests/test_new_feature.py")
  elif mode=="hash": (repo/"zoeos_integration/new_feature.py").write_text("drift\n"); run(repo,"add","zoeos_integration/new_feature.py")
  elif mode=="tracked": (repo/"README.md").write_text("drift\n")
  else: (repo/"extra.txt").write_text("extra\n")
  try: g.execute(d,repo,commit_message="x",component_version="1.21.5.5.19.55.12.4"); raise AssertionError
  except ReadinessOnlyLocalCommitExecutorError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo=init_repo()
try:
 d=readiness(); d["candidate_id"]="tampered"
 try: g.execute(d,repo,commit_message="x",component_version="1.21.5.5.19.55.12.4"); raise AssertionError
 except ReadinessOnlyLocalCommitExecutorError as e: assert "commit_execution_readiness_fingerprint_mismatch" in str(e)
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.execute(readiness(),td,commit_message="x",component_version="1.21.5.5.19.55.12.4"); raise AssertionError
 except ReadinessOnlyLocalCommitExecutorError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: out=g.execute(readiness(),repo,commit_message="receipt",component_version="1.21.5.5.19.55.12.4")
finally: td.cleanup()
changed=dict(out); changed["commit_sha"]="0"*40; assert "readiness_only_commit_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(out); false["push_performed"]=True; false.pop("readiness_only_commit_fingerprint"); false["readiness_only_commit_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "push_performed_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"readiness_only_commit_succeeds":"pass","required_test_failure_rejected":"pass","staged_path_drift_rejected":"pass","staged_blob_hash_drift_rejected":"pass","unstaged_tracked_drift_rejected":"pass","unexpected_untracked_file_rejected":"pass","readiness_tamper_rejected":"pass","non_git_repository_rejected":"pass","commit_receipt_tamper_detected":"pass","false_push_claim_rejected":"pass"},indent=2))
