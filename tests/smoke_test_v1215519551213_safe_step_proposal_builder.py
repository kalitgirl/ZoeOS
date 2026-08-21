import hashlib,json
from zoeos_integration.safe_step_proposal_builder import *
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
s={"schema_version":1,"component_version":"1.21.5.5.19.55.12.12","record_kind":"zoeos_verified_evolution_learning_summary","entry_count":2,"success_count":1,"failure_count":1,"reusable_rules":["Require explicit tests.","Prefer reversible bounded changes."],"source_entry_fingerprints":["a"*64,"b"*64],"next_step_guidance":"Prefer one small reversible change with explicit tests and rollback.","learning_only":True,"execution_authorized":False,"code_modified":False,"repository_action_performed":False,"network_action_performed":False,"project_command_executed":False}
s["learning_summary_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
b=SafeStepProposalBuilder()
cs=[{"candidate_id":"large","title":"Broader refactor","intent":"Refactor several modules.","files":[f"f{i}.py" for i in range(8)],"tests":["pytest tests/smoke.py"],"rollback":"Revert commit.","changes_existing_files":True,"changes_runtime_behavior":True},{"candidate_id":"small","title":"Add bounded proposal builder","intent":"Prepare one non-executable next step.","files":["zoeos_integration/safe_step_proposal_builder.py","tests/smoke.py"],"tests":["python3 tests/smoke.py","python3 -m py_compile zoeos_integration/safe_step_proposal_builder.py"],"rollback":"Delete additive files."}]
p=b.build(s,cs,component_version="1.21.5.5.19.55.12.13")
assert p["candidate_id"]=="small"; assert b.verify(p).ok
assert all(p[k] is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","promotion_authorized"))
t=dict(p); t["title"]="tampered"; assert not b.verify(t).ok
try: b.build(s,[{"title":"unsafe","intent":"x","files":["x"],"tests":["t"],"rollback":"r","destructive":True}],component_version="1.21.5.5.19.55.12.13")
except SafeStepProposalBuilderError: pass
else: raise AssertionError
bs=dict(s); bs["success_count"]=2
try: b.build(bs,cs,component_version="1.21.5.5.19.55.12.13")
except SafeStepProposalBuilderError: pass
else: raise AssertionError
print("PASS: 10 checks")
