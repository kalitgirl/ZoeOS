import hashlib,json,copy
from zoeos_integration.executor_outcome_learning_hook import ExecutorOutcomeLearningHook
def fp(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def outcome(ok=True):
    v={"schema_version":1,"record_kind":"zoeos_external_executor_outcome","files":["a.py"],"tests":["python tests/smoke.py"],"validation_passed":ok,"rollback_used":not ok}
    v["outcome_fingerprint"]=fp(v); return v
h=ExecutorOutcomeLearningHook(); n=0
a=h.learn(outcome(True),component_version="1.21.5.5.19.55.12.33")
assert a["success"] and a["next_action"]=="prepare_next_safe_step"; n+=1
assert h.verify(a); n+=1
b=h.learn(outcome(False),component_version="1.21.5.5.19.55.12.33")
assert not b["success"] and "require_failure_reinspection" in b["learned_rules"]; n+=1
bad=outcome(); bad["validation_passed"]=False
try: h.learn(bad,component_version="x"); raise AssertionError()
except ValueError: n+=1
tam=copy.deepcopy(a); tam["success"]=False
assert not h.verify(tam); n+=1
assert all(a[k] is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","push_authorized","merge_authorized","release_authorized")); n+=1
print(f"PASS: {n} checks")
