import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.test_evidence_bound_local_commit_executor import *
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(r,*a):
 p=subprocess.run(["git",*a],cwd=str(r),capture_output=True,text=True); assert p.returncode==0,p.stderr; return p.stdout.strip()
F={"a.py":"print(1)\n","tests/test_a.py":"assert True\n"}
def repo():
 td=tempfile.TemporaryDirectory(); r=Path(td.name); run(r,"init"); run(r,"config","user.name","T"); run(r,"config","user.email","t@x"); (r/"README").write_text("x"); run(r,"add","README"); run(r,"commit","-m","base")
 for p,v in F.items(): q=r/p; q.parent.mkdir(parents=True,exist_ok=True); q.write_text(v)
 run(r,"add","--",*sorted(F)); return td,r
def auth():
 h={p:hashlib.sha256(v.encode()).hexdigest() for p,v in F.items()}; a={"schema_version":1,"candidate_id":"small","exact_staged_paths":sorted(F),"exact_staged_hashes":h,"required_tests":["smoke","integrity"],"rollback_plan":"git reset --soft HEAD^","commit_scope":"local_only","local_commit_authorized_next":True,"authorization_only":True}; a["commit_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a
def ev(a):
 d={"schema_version":1,"source_commit_preparation_fingerprint":a["commit_preparation_fingerprint"],"candidate_id":a["candidate_id"],"verified_test_evidence":[{"test_name":"integrity","status":"completed","conclusion":"success","evidence_sha256":"1"*64},{"test_name":"smoke","status":"completed","conclusion":"success","evidence_sha256":"2"*64}],"rollback_plan":a["rollback_plan"],"commit_scope":"local_only","required_test_set_exact":True,"all_required_tests_completed":True,"all_required_tests_successful":True,"all_test_evidence_hashes_valid":True,"local_commit_execution_permitted_next":True,"evidence_gate_only":True}; d["required_test_evidence_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
g=TestEvidenceBoundLocalCommitExecutor(); td,r=repo(); a=auth(); d=ev(a); out=g.execute(a,d,r,commit_message="evidence-bound",component_version="1.21.5.5.19.55.12.2"); assert g.verify_receipt(out).ok; td.cleanup()
for mode,needle in [("binding","test_evidence_not_bound_to_commit_authorization"),("failed","test_not_successful"),("missing","required_test_names_mismatch"),("rollback","rollback_plan_mismatch")]:
 td,r=repo(); a=auth(); d=ev(a)
 if mode=="binding": d["source_commit_preparation_fingerprint"]="0"*64
 elif mode=="failed": d["verified_test_evidence"][0]["conclusion"]="failure"
 elif mode=="missing": d["verified_test_evidence"]=d["verified_test_evidence"][:1]
 else: d["rollback_plan"]="other"
 d.pop("required_test_evidence_fingerprint"); d["required_test_evidence_fingerprint"]=hashlib.sha256(c(d)).hexdigest()
 try: g.execute(a,d,r,commit_message="x",component_version="v"); raise AssertionError
 except TestEvidenceBoundLocalCommitExecutorError as e: assert needle in str(e)
 td.cleanup()
for mode,needle in [("path","staged_path_set_mismatch"),("hash","staged_blob_hash_mismatch"),("tracked","unstaged_tracked_drift_rejected"),("untracked","unexpected_untracked_files_rejected")]:
 td,r=repo(); a=auth(); d=ev(a)
 if mode=="path": run(r,"reset","HEAD","a.py")
 elif mode=="hash": (r/"a.py").write_text("drift"); run(r,"add","a.py")
 elif mode=="tracked": (r/"README").write_text("drift")
 else: (r/"extra").write_text("x")
 try: g.execute(a,d,r,commit_message="x",component_version="v"); raise AssertionError
 except TestEvidenceBoundLocalCommitExecutorError as e: assert needle in str(e)
 td.cleanup()
print(json.dumps({"valid_evidence_bound_commit":"pass","evidence_binding_enforced":"pass","failed_test_rejected":"pass","missing_test_rejected":"pass","rollback_binding_enforced":"pass","staged_path_drift_rejected":"pass","staged_hash_drift_rejected":"pass","tracked_drift_rejected":"pass","untracked_drift_rejected":"pass"},indent=2))
