import hashlib,json,copy
from zoeos_integration.cycle_resume_guard import CycleResumeGuard
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
ledger={"schema_version":1,"component_version":"1.21.5.5.19.55.12.36","record_kind":"zoeos_self_improvement_cycle_ledger","source_cycle_fingerprint":"1"*64,"stage_count":9,"checkpoints":[{"stage_order":1,"stage_name":"inspect_project_state","result_fingerprint":"2"*64,"success":True}],"completed_stage_count":1,"next_stage_order":2,"ledger_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
ledger["cycle_ledger_fingerprint"]=h(ledger)
snap={"schema_version":1,"record_kind":"zoeos_project_state_snapshot","working_tree_clean":True,"files":[]}; snap["snapshot_fingerprint"]=h(snap)
g=CycleResumeGuard(); n=0
d=g.evaluate(ledger,snap,component_version="1.21.5.5.19.55.12.37"); assert d["resume_allowed"] and d["next_stage_order"]==2; n+=1
assert g.verify(d); n+=1
st=copy.deepcopy(ledger); st.pop("cycle_ledger_fingerprint"); st["cycle_stopped"]=True; st["next_stage_order"]=None; st["cycle_ledger_fingerprint"]=h(st)
d2=g.evaluate(st,snap,component_version="x"); assert not d2["resume_allowed"]; n+=1
bad=copy.deepcopy(ledger); bad["next_stage_order"]=8
try:g.evaluate(bad,snap,component_version="x");raise AssertionError()
except ValueError:n+=1
tam=copy.deepcopy(d); tam["resume_allowed"]=False; assert not g.verify(tam); n+=1
print(f"PASS: {n} checks")
