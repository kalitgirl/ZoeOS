import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_execution_preparation_adapter import VerifiedExecutionPreparationAdapter,Error
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def decision():
 d={"schema_version":1,"component_version":"1.21.5.5.19.55.6","record_kind":"zoeos_verified_proposal_validation_decision","source_proposal_ranking_fingerprint":"a"*64,"candidate_id":"small","adaptive_risk":.4,"confidence":.8,"reversibility":.95,"testability":.95,"required_tests":["smoke","integrity"],"rollback_plan":"remove additive files","thresholds":{},"protected_invariants_verified":True,"tests_verified_present":True,"rollback_verified_present":True,"risk_threshold_verified":True,"quality_thresholds_verified":True,"execution_preparation_permitted_next":True,"validation_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}; d["proposal_validation_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
FILES=[{"path":"zoeos_integration/new_feature.py","operation":"create","content":"print(1)\n"},{"path":"tests/test_new_feature.py","content":"assert True\n"}]
g=VerifiedExecutionPreparationAdapter(); p=g.prepare(decision(),FILES,component_version="1.21.5.5.19.55.7"); assert g.verify(p).ok and p["exact_file_count"]==2 and p["code_modified"] is False
assert g.prepare(decision(),FILES,component_version="1.21.5.5.19.55.7")["execution_preparation_fingerprint"]==p["execution_preparation_fingerprint"]
for rows,needle in [([{"path":"../escape.py","content":"x"}],"path_must_be_repository_relative"),([{"path":".github/workflows/x.yml","content":"x"}],"protected_path_forbidden"),([{"path":"x.py","operation":"update","content":"x"}],"only_create_operation_allowed"),([{"path":"x.py","content":"x"},{"path":"x.py","content":"y"}],"duplicate_intended_path")]:
 try: g.prepare(decision(),rows,component_version="1.21.5.5.19.55.7"); raise AssertionError
 except Error as e: assert needle in str(e)
t=decision(); t["candidate_id"]="tampered"
try: g.prepare(t,FILES,component_version="1.21.5.5.19.55.7"); raise AssertionError
except Error as e: assert "proposal_validation_fingerprint_mismatch" in str(e)
changed=dict(p); changed["exact_file_count"]=3; assert "execution_preparation_fingerprint_mismatch" in g.verify(changed).reasons
print(json.dumps({"valid_decision_consumed":"pass","exact_create_only_plan":"pass","deterministic_plan":"pass","path_escape_rejected":"pass","protected_path_rejected":"pass","non_create_rejected":"pass","duplicate_path_rejected":"pass","decision_tamper_rejected":"pass","plan_tamper_detected":"pass"},indent=2))
