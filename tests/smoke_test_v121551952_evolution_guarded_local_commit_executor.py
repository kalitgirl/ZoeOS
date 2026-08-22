import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_guarded_local_commit_executor import EvolutionGuardedLocalCommitExecutor,EvolutionGuardedLocalCommitExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base")
 for p,v in FILES.items(): t=repo/p; t.parent.mkdir(parents=True,exist_ok=True); t.write_text(v)
 run(repo,"add","--",*sorted(FILES)); return td,repo
def auth():
 h={p:hashlib.sha256(v.encode()).hexdigest() for p,v in FILES.items()}
 a={"schema_version":1,"component_version":"1.21.5.5.19.51","record_kind":"zoeos_evolution_guarded_commit_preparation_authorization","guarded_staging_fingerprint":"a"*64,"candidate_id":"small-reversible-step","exact_staged_file_count":2,"exact_staged_paths":sorted(FILES),"exact_staged_hashes":h,"staged_path_set_reverified":True,"staged_blob_hashes_reverified":True,"unstaged_tracked_tree_clean_verified":True,"no_unexpected_untracked_files_verified":True,"required_tests":["smoke","integrity"],"rollback_plan":"git reset --soft HEAD^","commit_scope":"local_only","local_commit_authorized_next":True,"authorization_only":True,"repository_action_performed":False,"project_command_executed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 a["commit_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a
g=EvolutionGuardedLocalCommitExecutor()
td,repo=init_repo()
try:
 r=g.execute(auth(),repo,commit_message="evolution: add bounded feature",component_version="1.21.5.5.19.52"); assert g.verify_receipt(r).ok and r["push_performed"] is False
finally: td.cleanup()
for mode,needle in [("path","staged_path_set_mismatch"),("hash","staged_blob_hash_mismatch"),("tracked","unstaged_tracked_drift_rejected"),("untracked","unexpected_untracked_files_rejected")]:
 td,repo=init_repo()
 try:
  if mode=="path": run(repo,"reset","HEAD","tests/test_new_feature.py")
  elif mode=="hash": (repo/"zoeos_integration/new_feature.py").write_text("drift\n"); run(repo,"add","zoeos_integration/new_feature.py")
  elif mode=="tracked": (repo/"README.md").write_text("drift\n")
  else: (repo/"extra.txt").write_text("extra\n")
  try: g.execute(auth(),repo,commit_message="x",component_version="1.21.5.5.19.52"); raise AssertionError
  except EvolutionGuardedLocalCommitExecutorError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo=init_repo()
try:
 bad=auth(); bad["candidate_id"]="tampered"
 try: g.execute(bad,repo,commit_message="x",component_version="1.21.5.5.19.52"); raise AssertionError
 except EvolutionGuardedLocalCommitExecutorError as e: assert "commit_preparation_fingerprint_mismatch" in str(e)
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.execute(auth(),td,commit_message="x",component_version="1.21.5.5.19.52"); raise AssertionError
 except EvolutionGuardedLocalCommitExecutorError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: out=g.execute(auth(),repo,commit_message="receipt",component_version="1.21.5.5.19.52")
finally: td.cleanup()
changed=dict(out); changed["commit_sha"]="0"*40; assert "guarded_commit_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(out); false["push_performed"]=True; false.pop("guarded_commit_fingerprint"); false["guarded_commit_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "push_performed_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"authorized_exact_set_committed":"pass","committed_path_and_blob_hashes_verified":"pass","staged_path_drift_rejected":"pass","staged_blob_hash_drift_rejected":"pass","unstaged_tracked_drift_rejected":"pass","unexpected_untracked_file_rejected":"pass","authorization_tamper_rejected":"pass","non_git_repository_rejected":"pass","commit_receipt_tamper_detected":"pass","false_push_claim_rejected":"pass"},indent=2))
