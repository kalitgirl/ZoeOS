import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_exact_file_set_execution_verifier import VerifiedExactFileSetExecutionVerifier,VerifiedExactFileSetExecutionVerifierError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}

def plan():
    exact=[]
    for path,content in sorted(FILES.items()):
        payload=content.encode(); exact.append({"path":path,"operation":"create","sha256":hashlib.sha256(payload).hexdigest(),"byte_count":len(payload)})
    p={"schema_version":1,"component_version":"1.21.5.5.19.55.7","record_kind":"zoeos_verified_execution_preparation_plan","source_proposal_validation_fingerprint":"a"*64,"candidate_id":"small","exact_file_count":len(exact),"exact_files":exact,"create_only":True,"protected_paths_excluded":True,"required_tests":["smoke","integrity"],"rollback_plan":"remove additive files","execution_requires_hash_reverification":True,"execution_requires_clean_target_scope":True,"execution_requires_independent_executor":True,"preparation_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
    p["execution_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p

g=VerifiedExactFileSetExecutionVerifier()
with tempfile.TemporaryDirectory() as td:
    receipt=g.verify_execution_scope(plan(),Path(td),FILES,component_version="1.21.5.5.19.55.8")
    assert g.verify_receipt(receipt).ok and receipt["exact_file_count"]==2 and receipt["file_write_performed"] is False
with tempfile.TemporaryDirectory() as td:
    a=g.verify_execution_scope(plan(),Path(td),FILES,component_version="1.21.5.5.19.55.8")
    b=g.verify_execution_scope(plan(),Path(td),FILES,component_version="1.21.5.5.19.55.8")
    assert a["execution_verification_fingerprint"]==b["execution_verification_fingerprint"]
with tempfile.TemporaryDirectory() as td:
    repo=Path(td); (repo/"tests").mkdir(); (repo/"tests/test_new_feature.py").write_text("occupied\n")
    try: g.verify_execution_scope(plan(),repo,FILES,component_version="1.21.5.5.19.55.8"); raise AssertionError
    except VerifiedExactFileSetExecutionVerifierError as exc: assert "target_already_exists" in str(exc)
with tempfile.TemporaryDirectory() as td:
    bad=dict(FILES); bad["zoeos_integration/new_feature.py"]="changed\n"
    try: g.verify_execution_scope(plan(),Path(td),bad,component_version="1.21.5.5.19.55.8"); raise AssertionError
    except VerifiedExactFileSetExecutionVerifierError as exc: assert "intended_content_hash_mismatch" in str(exc)
with tempfile.TemporaryDirectory() as td:
    bad=dict(FILES); bad["extra.py"]="x\n"
    try: g.verify_execution_scope(plan(),Path(td),bad,component_version="1.21.5.5.19.55.8"); raise AssertionError
    except VerifiedExactFileSetExecutionVerifierError as exc: assert "intended_content_path_set_mismatch" in str(exc)
with tempfile.TemporaryDirectory() as td:
    repo=Path(td); badplan=plan(); badplan["exact_files"][0]["path"]="../escape.py"; badplan.pop("execution_preparation_fingerprint"); badplan["execution_preparation_fingerprint"]=hashlib.sha256(c(badplan)).hexdigest()
    contents={"../escape.py":FILES["tests/test_new_feature.py"],"zoeos_integration/new_feature.py":FILES["zoeos_integration/new_feature.py"]}
    try: g.verify_execution_scope(badplan,repo,contents,component_version="1.21.5.5.19.55.8"); raise AssertionError
    except VerifiedExactFileSetExecutionVerifierError as exc: assert "target_escapes_repository" in str(exc)
with tempfile.TemporaryDirectory() as td:
    tam=plan(); tam["candidate_id"]="other"
    try: g.verify_execution_scope(tam,Path(td),FILES,component_version="1.21.5.5.19.55.8"); raise AssertionError
    except VerifiedExactFileSetExecutionVerifierError as exc: assert "execution_preparation_fingerprint_mismatch" in str(exc)
with tempfile.TemporaryDirectory() as td:
    receipt=g.verify_execution_scope(plan(),Path(td),FILES,component_version="1.21.5.5.19.55.8")
changed=dict(receipt); changed["all_targets_absent"]=False
assert "execution_verification_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(receipt); false["file_write_performed"]=True; false.pop("execution_verification_fingerprint"); false["execution_verification_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "file_write_performed_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"fingerprint_valid_execution_plan_consumed":"pass","exact_file_set_verified":"pass","deterministic_verification_receipt":"pass","existing_target_rejected":"pass","payload_hash_drift_rejected":"pass","extra_content_path_rejected":"pass","repository_escape_rejected":"pass","execution_plan_tamper_rejected":"pass","receipt_tamper_detected":"pass","false_file_write_claim_rejected":"pass"},indent=2))
