import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_exact_set_staging_executor import VerifiedExactSetStagingExecutor,VerifiedExactSetStagingExecutorError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base")
 for p,v in FILES.items(): t=repo/p; t.parent.mkdir(parents=True,exist_ok=True); t.write_text(v)
 return td,repo
def auth():
 files=[{"path":p,"sha256":hashlib.sha256(v.encode()).hexdigest(),"status":"untracked"} for p,v in sorted(FILES.items())]
 a={"schema_version":1,"component_version":"1.21.5.5.19.55.10","record_kind":"zoeos_verified_staging_preparation_authorization","source_guarded_write_fingerprint":"a"*64,"candidate_id":"small","exact_file_count":len(files),"exact_files":files,"index_clean_verified":True,"tracked_working_tree_clean_verified":True,"untracked_path_set_exact":True,"written_hashes_reverified":True,"required_tests":["smoke","integrity"],"rollback_plan":"git reset then remove additive files","staging_authorized_next":True,"authorization_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False}
 a["staging_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a

g=VerifiedExactSetStagingExecutor()
td,repo=init_repo()
try:
 r=g.execute(auth(),repo,component_version="1.21.5.5.19.55.11"); assert g.verify_receipt(r).ok; assert sorted(run(repo,"diff","--cached","--name-only").splitlines())==sorted(FILES); assert r["commit_created"] is False
finally: td.cleanup()
for mode,needle in [("extra","untracked_path_set_mismatch"),("hash","authorized_file_hash_mismatch"),("tracked","tracked_working_tree_must_be_clean"),("index","index_must_be_clean")]:
 td,repo=init_repo()
 try:
  if mode=="extra": (repo/"extra.py").write_text("x\n")
  elif mode=="hash": (repo/"tests/test_new_feature.py").write_text("drift\n")
  elif mode=="tracked": (repo/"README.md").write_text("drift\n")
  else: (repo/"README.md").write_text("staged\n"); run(repo,"add","README.md")
  try: g.execute(auth(),repo,component_version="1.21.5.5.19.55.11"); raise AssertionError
  except VerifiedExactSetStagingExecutorError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo=init_repo()
try:
 bad=auth(); bad["candidate_id"]="tampered"
 try: g.execute(bad,repo,component_version="1.21.5.5.19.55.11"); raise AssertionError
 except VerifiedExactSetStagingExecutorError as e: assert "staging_preparation_fingerprint_mismatch" in str(e)
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.execute(auth(),td,component_version="1.21.5.5.19.55.11"); raise AssertionError
 except VerifiedExactSetStagingExecutorError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: out=g.execute(auth(),repo,component_version="1.21.5.5.19.55.11")
finally: td.cleanup()
changed=dict(out); changed["staged_file_count"]=3; assert "verified_staging_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(out); false["commit_created"]=True; false.pop("verified_staging_fingerprint"); false["verified_staging_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "commit_created_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"exact_authorized_set_staged":"pass","staged_blob_hashes_verified":"pass","extra_untracked_path_rejected":"pass","authorized_hash_drift_rejected":"pass","tracked_working_tree_drift_rejected":"pass","dirty_index_rejected":"pass","authorization_tamper_rejected":"pass","non_git_repository_rejected":"pass","staging_receipt_tamper_detected":"pass","false_commit_claim_rejected":"pass"},indent=2))
