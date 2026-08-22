import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_guarded_commit_preparation_verifier import EvolutionGuardedCommitPreparationVerifier,EvolutionGuardedCommitPreparationVerifierError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base")
 for p,v in FILES.items(): t=repo/p; t.parent.mkdir(parents=True,exist_ok=True); t.write_text(v)
 run(repo,"add","--",*sorted(FILES)); return td,repo
def receipt():
 h={p:hashlib.sha256(v.encode()).hexdigest() for p,v in FILES.items()}
 r={"schema_version":1,"component_version":"1.21.5.5.19.50","record_kind":"zoeos_evolution_guarded_exact_set_staging_receipt","staging_preparation_fingerprint":"a"*64,"candidate_id":"small-reversible-step","staged_file_count":2,"staged_paths":sorted(FILES),"staged_hashes":h,"index_clean_before_staging_verified":True,"tracked_working_tree_clean_before_staging_verified":True,"untracked_path_set_reverified":True,"authorized_hashes_reverified":True,"exact_path_set_staged":True,"staged_blob_hashes_verified":True,"required_tests":["smoke","integrity"],"rollback_plan":"git reset then remove created files","staging_performed":True,"commit_preparation_permitted_next":True,"repository_action_performed":True,"project_command_executed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 r["guarded_staging_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
g=EvolutionGuardedCommitPreparationVerifier()
td,repo=init_repo()
try:
 a=g.verify(receipt(),repo,component_version="1.21.5.5.19.51"); assert g.verify_authorization(a).ok and a["commit_scope"]=="local_only" and a["commit_created"] is False
finally: td.cleanup()
td,repo=init_repo()
try:
 a1=g.verify(receipt(),repo,component_version="1.21.5.5.19.51"); a2=g.verify(receipt(),repo,component_version="1.21.5.5.19.51"); assert a1["commit_preparation_fingerprint"]==a2["commit_preparation_fingerprint"]
finally: td.cleanup()
for mode,needle in [("path","staged_path_set_mismatch"),("hash","staged_blob_hash_mismatch"),("tracked","unstaged_tracked_drift_rejected"),("untracked","unexpected_untracked_files_rejected")]:
 td,repo=init_repo()
 try:
  if mode=="path": run(repo,"reset","HEAD","tests/test_new_feature.py")
  elif mode=="hash": (repo/"zoeos_integration/new_feature.py").write_text("drift\n"); run(repo,"add","zoeos_integration/new_feature.py")
  elif mode=="tracked": (repo/"README.md").write_text("drift\n")
  else: (repo/"extra.txt").write_text("extra\n")
  try: g.verify(receipt(),repo,component_version="1.21.5.5.19.51"); raise AssertionError
  except EvolutionGuardedCommitPreparationVerifierError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo=init_repo()
try:
 bad=receipt(); bad["candidate_id"]="tampered"
 try: g.verify(bad,repo,component_version="1.21.5.5.19.51"); raise AssertionError
 except EvolutionGuardedCommitPreparationVerifierError as e: assert "guarded_staging_fingerprint_mismatch" in str(e)
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.verify(receipt(),td,component_version="1.21.5.5.19.51"); raise AssertionError
 except EvolutionGuardedCommitPreparationVerifierError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: auth=g.verify(receipt(),repo,component_version="1.21.5.5.19.51")
finally: td.cleanup()
changed=dict(auth); changed["local_commit_authorized_next"]=False; assert "commit_preparation_fingerprint_mismatch" in g.verify_authorization(changed).reasons
false=dict(auth); false["commit_created"]=True; false.pop("commit_preparation_fingerprint"); false["commit_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "commit_created_must_be_false" in g.verify_authorization(false).reasons
print(json.dumps({"valid_staging_receipt_authorizes_local_commit":"pass","deterministic_commit_authorization":"pass","staged_path_set_drift_rejected":"pass","staged_blob_hash_drift_rejected":"pass","unstaged_tracked_drift_rejected":"pass","unexpected_untracked_file_rejected":"pass","staging_receipt_tamper_rejected":"pass","non_git_repository_rejected":"pass","authorization_tamper_detected":"pass","false_commit_claim_rejected":"pass"},indent=2))
