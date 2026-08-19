import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_guarded_non_force_push_executor import EvolutionGuardedNonForcePushExecutor,EvolutionGuardedNonForcePushExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
BRANCH="agent/evolution-test"
def init_repo(remote_has_base=True):
 root=tempfile.TemporaryDirectory(); rp=Path(root.name); bare=rp/"remote.git"; work=rp/"work"
 subprocess.run(["git","init","--bare",str(bare)],check=True,capture_output=True); subprocess.run(["git","init",str(work)],check=True,capture_output=True)
 run(work,"config","user.name","Test User"); run(work,"config","user.email","test@example.invalid"); (work/"README.md").write_text("base\n"); run(work,"add","README.md"); run(work,"commit","-m","base"); base=run(work,"rev-parse","HEAD"); run(work,"checkout","-b",BRANCH); run(work,"remote","add","origin",str(bare))
 if remote_has_base: run(work,"push","origin",f"{base}:refs/heads/{BRANCH}")
 (work/"feature.txt").write_text("evolution\n"); run(work,"add","feature.txt"); run(work,"commit","-m","evolution"); head=run(work,"rev-parse","HEAD"); return root,work,bare,base,head
def auth(base,head,remote):
 a={"schema_version":1,"component_version":"1.21.5.5.19.53","record_kind":"zoeos_evolution_guarded_push_preparation_authorization","guarded_commit_fingerprint":"a"*64,"candidate_id":"small-reversible-step","commit_sha":head,"previous_head":base,"committed_file_count":1,"committed_paths":["feature.txt"],"committed_hashes":{"feature.txt":hashlib.sha256(b"evolution\n").hexdigest()},"local_head_verified":True,"commit_parent_reverified":True,"committed_path_set_reverified":True,"committed_blob_hashes_reverified":True,"clean_repository_state_verified":True,"remote_name":"origin","remote_url":str(remote),"remote_url_verified":True,"source_branch":BRANCH,"target_branch":BRANCH,"protected_branch_excluded":True,"force_push_allowed":False,"delete_remote_branch_allowed":False,"push_authorized_next":True,"authorization_only":True,"repository_action_performed":False,"network_action_performed":False,"project_command_executed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 a["push_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a
g=EvolutionGuardedNonForcePushExecutor()
root,repo,remote,base,head=init_repo()
try:
 r=g.execute(auth(base,head,remote),repo,component_version="1.21.5.5.19.54"); assert g.verify_receipt(r).ok and r["force_push_used"] is False and r["remote_tip_after_push"]==head
finally: root.cleanup()
root,repo,remote,base,head=init_repo(False)
try:
 r=g.execute(auth(base,head,remote),repo,component_version="1.21.5.5.19.54"); assert r["remote_tip_before_push"] is None
finally: root.cleanup()
for mode,needle in [("head","local_head_mismatch"),("tracked","tracked_working_tree_not_clean"),("untracked","untracked_files_present"),("remote","remote_url_mismatch"),("branch","target_branch_mismatch")]:
 root,repo,remote,base,head=init_repo()
 try:
  a=auth(base,head,remote)
  if mode=="head": run(repo,"reset","--hard",base)
  elif mode=="tracked": (repo/"README.md").write_text("drift\n")
  elif mode=="untracked": (repo/"extra.txt").write_text("extra\n")
  elif mode=="remote": a["remote_url"]=str(remote)+"-wrong"; a.pop("push_preparation_fingerprint"); a["push_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest()
  else: a["source_branch"]=a["target_branch"]="agent/other"; a.pop("push_preparation_fingerprint"); a["push_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest()
  try: g.execute(a,repo,component_version="1.21.5.5.19.54"); raise AssertionError
  except EvolutionGuardedNonForcePushExecutorError as e: assert needle in str(e)
 finally: root.cleanup()
root,repo,remote,base,head=init_repo()
try:
 other=Path(root.name)/"other"; subprocess.run(["git","clone",str(remote),str(other)],check=True,capture_output=True); run(other,"config","user.name","Other"); run(other,"config","user.email","other@example.invalid"); run(other,"checkout",BRANCH); (other/"remote.txt").write_text("advance\n"); run(other,"add","remote.txt"); run(other,"commit","-m","advance"); run(other,"push","origin",BRANCH)
 try: g.execute(auth(base,head,remote),repo,component_version="1.21.5.5.19.54"); raise AssertionError
 except EvolutionGuardedNonForcePushExecutorError as e: assert "remote_tip_not_expected_previous_head" in str(e)
finally: root.cleanup()
root,repo,remote,base,head=init_repo()
try:
 bad=auth(base,head,remote); bad["commit_sha"]="0"*40
 try: g.execute(bad,repo,component_version="1.21.5.5.19.54"); raise AssertionError
 except EvolutionGuardedNonForcePushExecutorError as e: assert "push_preparation_fingerprint_mismatch" in str(e)
finally: root.cleanup()
root,repo,remote,base,head=init_repo()
try: out=g.execute(auth(base,head,remote),repo,component_version="1.21.5.5.19.54")
finally: root.cleanup()
changed=dict(out); changed["remote_tip_after_push"]="0"*40; assert "guarded_push_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(out); false["force_push_used"]=True; false.pop("guarded_push_fingerprint"); false["guarded_push_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "force_push_used_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"authorized_non_force_push_succeeds":"pass","new_remote_branch_push_supported":"pass","local_head_drift_rejected":"pass","tracked_working_tree_drift_rejected":"pass","untracked_files_rejected":"pass","remote_url_mismatch_rejected":"pass","target_branch_mismatch_rejected":"pass","stale_remote_tip_rejected":"pass","authorization_tamper_rejected":"pass","push_receipt_tamper_detected":"pass","false_force_push_claim_rejected":"pass"},indent=2))
