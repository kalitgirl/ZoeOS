import hashlib,json,copy
from zoeos_integration.bound_plan_reuse_learning_summary import BoundPlanReuseLearningSummary,BoundPlanReuseLearningSummaryError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def rec(i,outcome,blockers):
    v={"schema_version":1,"component_version":"1.21.5.5.19.55.12.22","record_kind":"zoeos_bound_plan_reuse_learning_record","source_bound_plan_reuse_fingerprint":str(i)*64,"candidate_id":f"c{i}","outcome":outcome,"blocker_reasons":blockers,"success_delta":1 if outcome=="reused" else 0,"failure_delta":0 if outcome=="reused" else 1,"reusable_lessons":["preserve binding"] if outcome=="reused" else ["reinspect after drift"],"learning_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
    v["bound_plan_reuse_learning_fingerprint"]=h(v); return v
s=BoundPlanReuseLearningSummary(); n=0
rows=[rec(1,"reused",[]),rec(2,"invalidated",["head_sha_changed"]),rec(3,"invalidated",["head_sha_changed","project_files_changed"])]
x=s.summarize(rows,component_version="1.21.5.5.19.55.12.23"); assert (x["success_count"],x["failure_count"])==(1,2); n+=1
assert x["ranked_blockers"][0]=={"reason":"head_sha_changed","count":2}; n+=1
assert s.verify(x); n+=1
try: s.summarize([rows[0],rows[0]],component_version="x"); raise AssertionError()
except BoundPlanReuseLearningSummaryError: n+=1
bad=copy.deepcopy(rows[1]); bad["failure_delta"]=0
try: s.summarize([bad],component_version="x"); raise AssertionError()
except BoundPlanReuseLearningSummaryError: n+=1
tampered=dict(x); tampered["success_count"]=9; assert not s.verify(tampered); n+=1
assert all(x[k] is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized")); n+=1
print(f"PASS: {n} checks")
