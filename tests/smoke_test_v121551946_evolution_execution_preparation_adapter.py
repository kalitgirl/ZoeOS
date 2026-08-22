import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_execution_preparation_adapter import EvolutionExecutionPreparationAdapter,EvolutionExecutionPreparationAdapterError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def decision():
 d={"schema_version":1,"component_version":"1.21.5.5.19.45","record_kind":"zoeos_evolution_proposal_validation_decision","proposal_fingerprint":"a"*64,"candidate_id":"small-reversible-step","adaptive_risk":.4,"confidence":.8,"reversibility":.95,"testability":.95,"required_tests":["smoke","integrity"],"rollback_plan":"remove the newly created files","thresholds":{},"protected_invariants_verified":True,"tests_verified_present":True,"rollback_verified_present":True,"risk_threshold_verified":True,"quality_thresholds_verified":True,"execution_preparation_permitted_next":True,"validation_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 d["proposal_validation_fingerprint"]=hashlib.sha256(c(d)).hexdigest(); return d
g=EvolutionExecutionPreparationAdapter(); files=[{"path":"zoeos_integration/new_feature.py","operation":"create","content":"print('safe')\n"},{"path":"tests/test_new_feature.py","operation":"create","content":"assert True\n"}]
p=g.prepare(decision(),files,component_version="1.21.5.5.19.46"); assert g.verify(p).ok and p["exact_file_count"]==2 and p["code_modified"] is False
assert g.prepare(decision(),files,component_version="1.21.5.5.19.46")["execution_preparation_fingerprint"]==p["execution_preparation_fingerprint"]
bad=decision(); bad["execution_preparation_permitted_next"]=False; bad.pop("proposal_validation_fingerprint"); bad["proposal_validation_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.prepare(bad,files,component_version="1.21.5.5.19.46"); raise AssertionError
except EvolutionExecutionPreparationAdapterError as e: assert "execution_preparation_permitted_next_required" in str(e)
for bf,needle in [([{"path":"../escape.py","content":"x"}],"path_must_be_repository_relative"),([{"path":".github/workflows/unsafe.yml","content":"x"}],"protected_path_forbidden"),([{"path":"zoeos_integration/x.py","operation":"update","content":"x"}],"only_create_operation_allowed"),([{"path":"x.py","content":"x"},{"path":"x.py","content":"y"}],"duplicate_intended_path")]:
 try: g.prepare(decision(),bf,component_version="1.21.5.5.19.46"); raise AssertionError
 except EvolutionExecutionPreparationAdapterError as e: assert needle in str(e)
tam=decision(); tam["candidate_id"]="other"
try: g.prepare(tam,files,component_version="1.21.5.5.19.46"); raise AssertionError
except EvolutionExecutionPreparationAdapterError as e: assert "validation_fingerprint_mismatch" in str(e)
changed=dict(p); changed["exact_file_count"]=3; assert "execution_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["project_command_executed"]=True; false.pop("execution_preparation_fingerprint"); false["execution_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "project_command_executed_must_be_false" in g.verify(false).reasons
print(json.dumps({"valid_decision_prepares_exact_plan":"pass","deterministic_preparation":"pass","execution_permission_required":"pass","path_escape_rejected":"pass","protected_workflow_path_rejected":"pass","create_only_scope_enforced":"pass","duplicate_path_rejected":"pass","validation_decision_tamper_rejected":"pass","plan_tamper_detected":"pass","false_project_command_claim_rejected":"pass"},indent=2))
