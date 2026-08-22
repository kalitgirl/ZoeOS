import copy, hashlib, json
from zoeos_integration.cycle_outcome_learning_bridge import CycleOutcomeLearningBridge, CycleOutcomeLearningBridgeError

def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def outcome():
    rows=[
        {"stage_order":1,"stage_name":"inspect_project_state","result_fingerprint":"1"*64,"success":True},
        {"stage_order":2,"stage_name":"prepare_bounded_candidates","result_fingerprint":"2"*64,"success":True},
    ]
    v={"schema_version":1,"component_version":"1.21.5.5.19.55.12.48","record_kind":"zoeos_verified_cycle_outcome_summary","source_cycle_plan_fingerprint":"3"*64,"source_completion_decision_fingerprint":"4"*64,"source_completed_ledger_fingerprint":"5"*64,"stage_count":2,"completed_stage_count":2,"all_stages_successful":True,"stage_results":rows,"learned_rules_carried_forward":["retain_declared_tests"],"recommended_next_action":"feed_verified_cycle_outcome_into_learning","summary_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
    v["verified_cycle_outcome_fingerprint"]=h(v); return v

b=CycleOutcomeLearningBridge(); n=0; o=outcome()
s=b.build(o,component_version="1.21.5.5.19.55.12.49")
assert s["source_kind"]=="verified_cycle_outcome" and s["success_count"]==1; n+=1
assert "preserve_successful_stage:inspect_project_state" in s["reusable_rules"]; n+=1
assert b.verify(s); n+=1
tam=copy.deepcopy(o); tam["completed_stage_count"]=1
try: b.build(tam,component_version="x"); raise AssertionError()
except CycleOutcomeLearningBridgeError: n+=1
bad=copy.deepcopy(o); bad["stage_results"][0]["success"]=False; bad["verified_cycle_outcome_fingerprint"]=h({k:v for k,v in bad.items() if k!="verified_cycle_outcome_fingerprint"})
try: b.build(bad,component_version="x"); raise AssertionError()
except CycleOutcomeLearningBridgeError: n+=1
ts=copy.deepcopy(s); ts["success_count"]=0; assert not b.verify(ts); n+=1
print(f"PASS: {n} checks")
