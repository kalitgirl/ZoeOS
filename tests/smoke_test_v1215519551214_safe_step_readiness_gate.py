import copy,hashlib,json
from zoeos_integration.safe_step_readiness_gate import SafeStepReadinessGate,SafeStepReadinessGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def h(v): return hashlib.sha256(c(v)).hexdigest()
p={"schema_version":1,"component_version":"1.21.5.5.19.55.12.13","record_kind":"zoeos_prepared_safe_next_step","candidate_id":"candidate-1","title":"Bounded additive change","intent":"Add verifier","files":["zoeos_integration/example.py"],"tests":["python3 tests/smoke_example.py"],"rollback":"Remove additive files.","risk_score":3,"selection_reasons":["explicit_tests"],"rejected_candidate_count":0,"learning_summary_fingerprint":"a"*64,"learning_rules_applied":[],"next_step_guidance":"bounded","proposal_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"promotion_authorized":False}
p["safe_step_proposal_fingerprint"]=h(p)
g=SafeStepReadinessGate(); s={"repository_full_name":"kalitgirl/ZoeOS","branch":"agent/example","head_sha":"1"*40,"working_tree_clean":True,"network_required":False,"untrusted_commands_required":False}
e=[{"test":"python3 tests/smoke_example.py","passed":True,"evidence_sha256":"b"*64}]
n=0
d=g.evaluate(p,s,e,component_version="1.21.5.5.19.55.12.14"); assert d["ready"]; n+=1
assert g.verify(d).ok; n+=1
assert d["execution_authorized"] is False and d["repository_mutation_authorized"] is False; n+=1
q=copy.deepcopy(p); q["files"]=["evil.py"]
try: g.evaluate(q,s,e,component_version="x"); raise AssertionError()
except SafeStepReadinessGateError: n+=1
x=dict(s); x["branch"]="main"; r=g.evaluate(p,x,e,component_version="x"); assert not r["ready"] and "protected_branch_forbidden" in r["reasons"]; n+=1
r=g.evaluate(p,s,[],component_version="x"); assert not r["ready"] and "exact_test_set_required" in r["reasons"]; n+=1
r=g.evaluate(p,s,[dict(e[0],passed=False)],component_version="x"); assert not r["ready"] and any(z.startswith("test_failed:") for z in r["reasons"]); n+=1
r=g.evaluate(p,s,[dict(e[0],evidence_sha256="")],component_version="x"); assert not r["ready"] and any("test_evidence_sha256_required" in z for z in r["reasons"]); n+=1
z=dict(d); z["ready"]=False; assert not g.verify(z).ok; n+=1
x=dict(s); x["network_required"]=True; r=g.evaluate(p,x,e,component_version="x"); assert not r["ready"] and "network_required_forbidden" in r["reasons"]; n+=1
print(f"PASS: {n} checks")
