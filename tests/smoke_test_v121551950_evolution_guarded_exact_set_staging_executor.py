import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_guarded_exact_set_staging_executor import EvolutionGuardedExactSetStagingExecutor,EvolutionGuardedExactSetStagingExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base")
 for path,content in FILES.items(): target=repo/path; target.parent.mkdir(parents=True,exist_ok=True); target.write_text(content)
 return td,repo
def authorization():
 files=[{"path":p,"sha256":hashlib.sha256(v.encode()).hexdigest(),"status":"untracked"} for p,v in sorted(FILES.items())]
 a={"schema_version":1,"component_version":"1.21.5.5.19.49","record_kind":"zoeos_evolution_staging_preparation_authorization","guarded_write_fingerprint":"a"*64,"candidate_id":"small-reversible-step","exact_file_count":len(files),"exact_files":files,"index_clean_verified":True,"tracked_working_tree_clean_verified":True,"untracked_path_set_exact":True,"written_hashes_reverified":True,"required_tests":["smoke","integrity"],"rollback_plan":"git reset then remove files","staging_authorized_next":True,"authorization_only":True,"repository_action_performed":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; a["staging_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a
g=EvolutionGuardedExactSetStagingExecutor()
td,repo=init_repo()
try:
 r=g.execute(authorization(),repo,component_version="1.21.5.5.19.50"); assert g.verify_receipt(r).ok; assert r["commit_created"] is False; assert sorted(run(repo,"diff","--cached","--name-only").splitlines())==sorted(FILES)
finally: td.cleanup()
td,repo=init_repo()
try:
 r=g.execute(authorization(),repo,component_version="1.21.5.5.19.50"); assert r["staged_hashes"]=={p:hashlib.sha256(v.encode()).hexdigest() for p,v in FILES.items()}
finally: td.cleanup()
for setup,needle in [("extra","untracked_path_set_mismatch"),("drift","authorized_file_hash_mismatch"),("tracked","tracked_working_tree_must_be_clean"),("index","index_must_be_clean")]:
 td,repo=init_repo()
 try:
  if setup=="extra": (repo/"extra.py").write_text("x\n")
  elif setup=="drift": (repo/"tests/test_new_feature.py").write_text("drift\n")
  elif setup=="tracked": (repo/"README.md").write_text("changed\n")
  else: (repo/"README.md").write_text("staged\n"); run(repo,"add","README.md")
  try: g.execute(authorization(),repo,component_version="1.21.5.5.19.50"); raise AssertionError
  except EvolutionGuardedExactSetStagingExecutorError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo=init_repo()
try:
 bad=authorization(); bad["candidate_id"]="tampered"
 try: g.execute(bad,repo,component_version="1.21.5.5.19.50"); raise AssertionError
 except EvolutionGuardedExactSetStagingExecutorError as e: assert "staging_preparation_fingerprint_mismatch" in str(e)
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.execute(authorization(),td,component_version="1.21.5.5.19.50"); raise AssertionError
 except EvolutionGuardedExactSetStagingExecutorError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: out=g.execute(authorization(),repo,component_version="1.21.5.5.19.50")
finally: td.cleanup()
changed=dict(out); changed["staged_file_count"]=3; assert "guarded_staging_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(out); false["commit_created"]=True; false.pop("guarded_staging_fingerprint"); false["guarded_staging_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "commit_created_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"exact_authorized_set_staged":"pass","staged_blob_hashes_verified":"pass","extra_untracked_path_rejected":"pass","authorized_hash_drift_rejected":"pass","tracked_working_tree_drift_rejected":"pass","dirty_index_rejected":"pass","authorization_tamper_rejected":"pass","non_git_repository_rejected":"pass","staging_receipt_tamper_detected":"pass","false_commit_claim_rejected":"pass"},indent=2))
