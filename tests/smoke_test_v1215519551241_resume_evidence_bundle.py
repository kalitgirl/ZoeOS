import copy, hashlib, json
from zoeos_integration.resume_evidence_bundle import ResumeEvidenceBundleBuilder, ResumeEvidenceBundleError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def decision(kind, fpfield, guard, allow, next_name=True):
    v={"schema_version":1,"component_version":"x","record_kind":kind,"source_cycle_plan_fingerprint":"1"*64,"source_cycle_ledger_fingerprint":"2"*64,"current_snapshot_fingerprint":"3"*64,"repository_full_name":"kalitgirl/ZoeOS","branch":"agent/example","head_sha":"a"*40,"completed_stage_count":1,"next_stage_order":2,"blockers":[],guard:True,allow:True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
    if next_name: v["next_stage_name"]="prepare_bounded_candidates"
    v[fpfield]=h(v); return v
p=decision("zoeos_cycle_plan_bound_resume_decision","cycle_plan_bound_resume_fingerprint","binding_guard_only","resume_allowed")
f=decision("zoeos_inspection_checkpoint_freshness_decision","inspection_checkpoint_freshness_fingerprint","freshness_guard_only","fresh_for_resume",False)
b=ResumeEvidenceBundleBuilder(); n=0
out=b.build(p,f,component_version="1.21.5.5.19.55.12.41"); assert out["resume_ready"]; n+=1
assert b.verify(out); n+=1
bad=copy.deepcopy(f); bad["head_sha"]="b"*40; bad["inspection_checkpoint_freshness_fingerprint"]=h({k:v for k,v in bad.items() if k!="inspection_checkpoint_freshness_fingerprint"})
try:b.build(p,bad,component_version="x");raise AssertionError()
except ResumeEvidenceBundleError:n+=1
blocked=copy.deepcopy(f); blocked["fresh_for_resume"]=False; blocked["blockers"]=["stale"]; blocked["inspection_checkpoint_freshness_fingerprint"]=h({k:v for k,v in blocked.items() if k!="inspection_checkpoint_freshness_fingerprint"})
try:b.build(p,blocked,component_version="x");raise AssertionError()
except ResumeEvidenceBundleError:n+=1
tam=copy.deepcopy(out); tam["next_stage_name"]="other"; assert not b.verify(tam); n+=1
print(f"PASS: {n} checks")
