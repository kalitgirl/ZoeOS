import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_remote_tip_observation_gate import VerifiedRemoteTipObservationGate,VerifiedRemoteTipObservationGateError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
def setup():
 td=tempfile.TemporaryDirectory(); root=Path(td.name); bare=root/"remote.git"; work=root/"work"
 run(root,"init","--bare",str(bare)); run(root,"clone",str(bare),str(work)); run(work,"config","user.name","Test"); run(work,"config","user.email","test@example.invalid")
 run(work,"checkout","-b","agent/evolution-safe-step"); (work/"base.txt").write_text("base\n"); run(work,"add","base.txt"); run(work,"commit","-m","base"); run(work,"push","-u","origin","agent/evolution-safe-step")
 previous=run(work,"rev-parse","HEAD"); (work/"next.txt").write_text("next\n"); run(work,"add","next.txt"); run(work,"commit","-m","next"); commit=run(work,"rev-parse","HEAD")
 return td,bare,work,previous,commit

def prep(url,previous,commit,branch="agent/evolution-safe-step"):
 a={"schema_version":1,"component_version":"1.21.5.5.19.55.12.5","record_kind":"zoeos_readiness_commit_push_preparation_authorization","source_readiness_only_commit_fingerprint":"a"*64,"candidate_id":"small","commit_sha":commit,"previous_head":previous,"committed_paths":["next.txt"],"committed_hashes":{"next.txt":"b"*64},"verified_test_count":2,"verified_test_evidence":[{"test_name":"integrity","status":"completed","conclusion":"success","evidence_sha256":"1"*64},{"test_name":"smoke","status":"completed","conclusion":"success","evidence_sha256":"2"*64}],"remote_name":"origin","remote_url":str(url),"target_branch":branch,"exact_local_head_verified":True,"current_branch_verified":True,"clean_repository_verified":True,"remote_identity_verified":True,"protected_target_branch_rejected":True,"non_force_push_only":True,"remote_tip_observation_required_next":True,"push_execution_authorized":False,"preparation_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"push_performed":False,"force_push_used":False,"merge_performed":False,"promotion_performed":False}
 a["push_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a

g=VerifiedRemoteTipObservationGate()
td,bare,work,previous,commit=setup()
try:
 o=g.observe(prep(bare,previous,commit),component_version="1.21.5.5.19.55.12.6"); assert g.verify(o).ok and o["remote_tip_sha"]==previous and o["push_performed"] is False
finally: td.cleanup()
td,bare,work,previous,commit=setup()
try:
 o=g.observe(prep(bare,previous,commit,"agent/new-branch"),component_version="1.21.5.5.19.55.12.6"); assert o["remote_branch_absent"] is True
finally: td.cleanup()
print(json.dumps({"existing_remote_tip_matches_previous_head":"pass","absent_remote_branch_permits_new_branch_path":"pass"},indent=2))
