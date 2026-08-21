import copy,hashlib,json
from zoeos_integration.readiness_learning_hook import ReadinessLearningHook,ReadinessLearningHookError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def d(ready=True,reasons=None):
 x={"schema_version":1,"component_version":"1.21.5.5.19.55.12.14","record_kind":"zoeos_safe_step_readiness_decision","ready":ready,"reasons":list(reasons or []),"candidate_id":"candidate-1","safe_step_proposal_fingerprint":"a"*64,"repository_full_name":"kalitgirl/ZoeOS","branch":"agent/example","head_sha":"1"*40,"working_tree_clean":True,"files":["x.py"],"tests":["pytest x"],"test_evidence":[{"test":"pytest x","passed":ready,"evidence_sha256":"b"*64}],"rollback":"remove additive files","readiness_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}; x["readiness_fingerprint"]=h(x); return x
g=ReadinessLearningHook(); n=0
r=g.learn(d(True),component_version="1.21.5.5.19.55.12.15"); assert r["outcome"]=="ready" and g.verify(r); n+=1
b=g.learn(d(False,["protected_branch_forbidden","exact_test_set_required"]),component_version="1.21.5.5.19.55.12.15"); assert b["failure_delta"]==1 and g.verify(b); n+=1
assert "prepare changes only on an isolated non-protected branch" in b["reusable_lessons"]; n+=1
assert "collect evidence for exactly the tests declared by the proposal" in b["reusable_lessons"]; n+=1
t=copy.deepcopy(d(True)); t["head_sha"]="2"*40
try: g.learn(t,component_version="x"); raise AssertionError()
except ReadinessLearningHookError: n+=1
try: g.learn(d(False,[]),component_version="x"); raise AssertionError()
except ReadinessLearningHookError: n+=1
z=dict(r); z["success_delta"]=0; assert not g.verify(z); n+=1
assert r["execution_authorized"] is False and r["repository_mutation_authorized"] is False; n+=1
print(f"PASS: {n} checks")
