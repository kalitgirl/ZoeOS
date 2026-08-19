import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_exact_file_set_execution_verifier import EvolutionExactFileSetExecutionVerifier,EvolutionExactFileSetExecutionVerifierError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def plan():
 exact=[]
 for path,content in sorted(FILES.items()):
  b=content.encode(); exact.append({"path":path,"operation":"create","sha256":hashlib.sha256(b).hexdigest(),"byte_count":len(b)})
 p={"schema_version":1,"component_version":"1.21.5.5.19.46","record_kind":"zoeos_evolution_execution_preparation_plan","proposal_validation_fingerprint":"a"*64,"candidate_id":"small-reversible-step","exact_file_count":len(exact),"exact_files":exact,"create_only":True,"protected_paths_excluded":True,"required_tests":["smoke","integrity"],"rollback_plan":"remove the newly created files","execution_requires_hash_reverification":True,"execution_requires_clean_target_scope":True,"execution_requires_independent_executor":True,"preparation_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 p["execution_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
g=EvolutionExactFileSetExecutionVerifier()
with tempfile.TemporaryDirectory() as td:
 r=g.verify_execution_scope(plan(),td,FILES,component_version="1.21.5.5.19.47"); assert g.verify_receipt(r).ok and r["file_write_performed"] is False
with tempfile.TemporaryDirectory() as td:
 r1=g.verify_execution_scope(plan(),td,FILES,component_version="1.21.5.5.19.47"); r2=g.verify_execution_scope(plan(),td,FILES,component_version="1.21.5.5.19.47"); assert r1["execution_verification_fingerprint"]==r2["execution_verification_fingerprint"]
with tempfile.TemporaryDirectory() as td:
 repo=Path(td); (repo/"zoeos_integration").mkdir(); (repo/"zoeos_integration/new_feature.py").write_text("occupied\n")
 try: g.verify_execution_scope(plan(),repo,FILES,component_version="1.21.5.5.19.47"); raise AssertionError
 except EvolutionExactFileSetExecutionVerifierError as e: assert "target_already_exists" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=dict(FILES); bad["zoeos_integration/new_feature.py"]="changed\n"
 try: g.verify_execution_scope(plan(),td,bad,component_version="1.21.5.5.19.47"); raise AssertionError
 except EvolutionExactFileSetExecutionVerifierError as e: assert "intended_content_hash_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=dict(FILES); bad["extra.py"]="x\n"
 try: g.verify_execution_scope(plan(),td,bad,component_version="1.21.5.5.19.47"); raise AssertionError
 except EvolutionExactFileSetExecutionVerifierError as e: assert "intended_content_path_set_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=plan(); bad["exact_files"][0]["path"]="../escape.py"; bad.pop("execution_preparation_fingerprint"); bad["execution_preparation_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); contents={"../escape.py":FILES["tests/test_new_feature.py"],"zoeos_integration/new_feature.py":FILES["zoeos_integration/new_feature.py"]}
 try: g.verify_execution_scope(bad,td,contents,component_version="1.21.5.5.19.47"); raise AssertionError
 except EvolutionExactFileSetExecutionVerifierError as e: assert "target_escapes_repository" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=plan(); bad["candidate_id"]="tampered"
 try: g.verify_execution_scope(bad,td,FILES,component_version="1.21.5.5.19.47"); raise AssertionError
 except EvolutionExactFileSetExecutionVerifierError as e: assert "plan_fingerprint_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td: receipt=g.verify_execution_scope(plan(),td,FILES,component_version="1.21.5.5.19.47")
changed=dict(receipt); changed["all_targets_absent"]=False; assert "execution_verification_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(receipt); false["file_write_performed"]=True; false.pop("execution_verification_fingerprint"); false["execution_verification_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "file_write_performed_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"valid_plan_scope_verified":"pass","deterministic_verification_receipt":"pass","existing_target_rejected":"pass","content_hash_drift_rejected":"pass","extra_content_path_rejected":"pass","repository_escape_rejected":"pass","plan_tamper_rejected":"pass","receipt_tamper_detected":"pass","false_file_write_claim_rejected":"pass"},indent=2))
