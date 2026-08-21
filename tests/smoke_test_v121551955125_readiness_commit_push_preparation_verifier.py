import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.readiness_commit_push_preparation_verifier import ReadinessCommitPushPreparationVerifier,ReadinessCommitPushPreparationVerifierError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); run(repo,"checkout","-b","agent/evolution-safe-step"); (repo/"new.py").write_text("safe\n"); run(repo,"add","new.py"); run(repo,"commit","-m","safe"); run(repo,"remote","add","origin","https://example.invalid/kalitgirl/ZoeOS.git"); return td,repo
def receipt(repo):
 sha=run(repo,"rev-parse","HEAD"); blob=run(repo,"show",f"{sha}:new.py").encode()
 r={"schema_version":1,"component_version":"1.21.5.5.19.55.12.4","record_kind":"zoeos_readiness_only_local_commit_receipt","source_commit_execution_readiness_fingerprint":"a"*64,"candidate_id":"small","previous_head":sha,"commit_sha":sha,"commit_message":"safe","committed_file_count":1,"committed_paths":["new.py"],"committed_hashes":{"new.py":hashlib.sha256(blob).hexdigest()},"verified_test_count":2,"verified_test_evidence":[{"test_name":"integrity","status":"completed","conclusion":"success","evidence_sha256":"1"*64},{"test_name":"smoke","status":"completed","conclusion":"success","evidence_sha256":"2"*64}],"test_evidence_required_for_commit":True,"readiness_only_path_enforced":True,"commit_parent_verified":True,"committed_path_set_verified":True,"committed_blob_hashes_verified":True,"clean_repository_after_commit_verified":True,"commit_scope":"local_only","commit_created":True,"push_preparation_permitted_next":True,"repository_action_performed":True,"network_action_performed":False,"project_command_executed":False,"push_performed":False,"force_push_used":False,"merge_performed":False,"promotion_performed":False}
 r["readiness_only_commit_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
g=ReadinessCommitPushPreparationVerifier()
td,repo=init_repo()
try:
 a=g.verify(receipt(repo),repo,remote_name="origin",expected_remote_url="https://example.invalid/kalitgirl/ZoeOS.git",target_branch="agent/evolution-safe-step",component_version="1.21.5.5.19.55.12.5")
 assert g.verify_authorization(a).ok and a["remote_tip_observation_required_next"] and not a["push_execution_authorized"]
finally: td.cleanup()
for mode,needle in [("head","local_head_mismatch"),("branch","current_branch_mismatch"),("tracked","tracked_tree_not_clean"),("untracked","untracked_files_present"),("remote","remote_url_mismatch")]:
 td,repo=init_repo()
 try:
  r=receipt(repo)
  if mode=="head": (repo/"other.py").write_text("x\n"); run(repo,"add","other.py"); run(repo,"commit","-m","other")
  elif mode=="branch": run(repo,"checkout","-b","other")
  elif mode=="tracked": (repo/"new.py").write_text("drift\n")
  elif mode=="untracked": (repo/"extra.py").write_text("x\n")
  expected="https://wrong.invalid/repo.git" if mode=="remote" else "https://example.invalid/kalitgirl/ZoeOS.git"
  try: g.verify(r,repo,remote_name="origin",expected_remote_url=expected,target_branch="agent/evolution-safe-step",component_version="1.21.5.5.19.55.12.5"); raise AssertionError
  except ReadinessCommitPushPreparationVerifierError as e: assert needle in str(e)
 finally: td.cleanup()
td,repo=init_repo()
try:
 try: g.verify(receipt(repo),repo,remote_name="origin",expected_remote_url="https://example.invalid/kalitgirl/ZoeOS.git",target_branch="main",component_version="1.21.5.5.19.55.12.5"); raise AssertionError
 except ReadinessCommitPushPreparationVerifierError as e: assert "protected_target_branch_rejected" in str(e)
finally: td.cleanup()
td,repo=init_repo()
try:
 r=receipt(repo); r["candidate_id"]="tampered"
 try: g.verify(r,repo,remote_name="origin",expected_remote_url="https://example.invalid/kalitgirl/ZoeOS.git",target_branch="agent/evolution-safe-step",component_version="1.21.5.5.19.55.12.5"); raise AssertionError
 except ReadinessCommitPushPreparationVerifierError as e: assert "readiness_only_commit_fingerprint_mismatch" in str(e)
finally: td.cleanup()
changed=dict(a); changed["push_execution_authorized"]=True
assert "push_preparation_fingerprint_mismatch" in g.verify_authorization(changed).reasons
false=dict(a); false["force_push_used"]=True; false.pop("push_preparation_fingerprint"); false["push_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "force_push_used_must_be_false" in g.verify_authorization(false).reasons
print(json.dumps({"valid_readiness_commit_prepares_push":"pass","local_head_drift_rejected":"pass","branch_mismatch_rejected":"pass","tracked_drift_rejected":"pass","untracked_file_rejected":"pass","remote_identity_mismatch_rejected":"pass","protected_branch_rejected":"pass","commit_receipt_tamper_rejected":"pass","authorization_tamper_detected":"pass","false_force_push_claim_rejected":"pass"},indent=2))
