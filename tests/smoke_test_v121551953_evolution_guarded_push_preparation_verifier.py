import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_guarded_push_preparation_verifier import EvolutionGuardedPushPreparationVerifier,EvolutionGuardedPushPreparationVerifierError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}; REMOTE="https://example.invalid/kalitgirl/ZoeOS.git"; BRANCH="agent/evolution-test"
def init_repo(branch=BRANCH):
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base"); before=run(repo,"rev-parse","HEAD"); run(repo,"checkout","-b",branch)
 for p,v in FILES.items(): t=repo/p; t.parent.mkdir(parents=True,exist_ok=True); t.write_text(v)
 run(repo,"add","--",*sorted(FILES)); run(repo,"commit","-m","evolution change"); after=run(repo,"rev-parse","HEAD"); run(repo,"remote","add","origin",REMOTE); return td,repo,before,after
def receipt(before,after):
 h={p:hashlib.sha256(v.encode()).hexdigest() for p,v in FILES.items()}
 r={"schema_version":1,"component_version":"1.21.5.5.19.52","record_kind":"zoeos_evolution_guarded_local_commit_receipt","commit_preparation_fingerprint":"a"*64,"candidate_id":"small-reversible-step","previous_head":before,"commit_sha":after,"commit_message":"evolution change","committed_file_count":2,"committed_paths":sorted(FILES),"committed_hashes":h,"commit_parent_verified":True,"committed_path_set_verified":True,"committed_blob_hashes_verified":True,"index_clean_after_commit_verified":True,"tracked_tree_clean_after_commit_verified":True,"no_untracked_files_after_commit_verified":True,"required_tests":["smoke","integrity"],"rollback_plan":"git reset --hard previous-head","commit_scope":"local_only","commit_created":True,"push_preparation_permitted_next":True,"repository_action_performed":True,"project_command_executed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 r["guarded_commit_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
g=EvolutionGuardedPushPreparationVerifier()
td,repo,before,after=init_repo()
try:
 a=g.verify(receipt(before,after),repo,remote_name="origin",expected_remote_url=REMOTE,target_branch=BRANCH,component_version="1.21.5.5.19.53"); assert g.verify_authorization(a).ok and a["push_performed"] is False
finally: td.cleanup()
for mode,needle in [("head","local_head_mismatch"),("tracked","tracked_working_tree_not_clean"),("untracked","untracked_files_present"),("remote","remote_url_mismatch"),("branch","target_branch_must_equal_current_branch")]:
 td,repo,before,after=init_repo()
 try:
  kw={"remote_name":"origin","expected_remote_url":REMOTE,"target_branch":BRANCH,"component_version":"1.21.5.5.19.53"}
  if mode=="head": run(repo,"reset","--hard",before)
  elif mode=="tracked": (repo/"README.md").write_text("drift\n")
  elif mode=="untracked": (repo/"extra.txt").write_text("extra\n")
  elif mode=="remote": kw["expected_remote_url"]="https://wrong.invalid/repo.git"
  else: kw["target_branch"]="agent/other"
  try: g.verify(receipt(before,after),repo,**kw); raise AssertionError
  except EvolutionGuardedPushPreparationVerifierError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo,before,after=init_repo(branch="main")
try:
 try: g.verify(receipt(before,after),repo,remote_name="origin",expected_remote_url=REMOTE,target_branch="main",component_version="1.21.5.5.19.53"); raise AssertionError
 except EvolutionGuardedPushPreparationVerifierError as e: assert "protected_branch_rejected" in str(e)
finally: td.cleanup()
td,repo,before,after=init_repo()
try:
 bad=receipt(before,after); bad["commit_sha"]="0"*40
 try: g.verify(bad,repo,remote_name="origin",expected_remote_url=REMOTE,target_branch=BRANCH,component_version="1.21.5.5.19.53"); raise AssertionError
 except EvolutionGuardedPushPreparationVerifierError as e: assert "guarded_commit_fingerprint_mismatch" in str(e)
finally: td.cleanup()
td,repo,before,after=init_repo()
try: auth=g.verify(receipt(before,after),repo,remote_name="origin",expected_remote_url=REMOTE,target_branch=BRANCH,component_version="1.21.5.5.19.53")
finally: td.cleanup()
changed=dict(auth); changed["target_branch"]="agent/tampered"; assert "push_preparation_fingerprint_mismatch" in g.verify_authorization(changed).reasons
false=dict(auth); false["push_performed"]=True; false.pop("push_preparation_fingerprint"); false["push_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "push_performed_must_be_false" in g.verify_authorization(false).reasons
print(json.dumps({"valid_commit_receipt_authorizes_push_preparation":"pass","local_head_mismatch_rejected":"pass","tracked_working_tree_drift_rejected":"pass","untracked_files_rejected":"pass","remote_url_mismatch_rejected":"pass","target_branch_mismatch_rejected":"pass","protected_branch_rejected":"pass","commit_receipt_tamper_rejected":"pass","authorization_tamper_detected":"pass","false_push_claim_rejected":"pass"},indent=2))
