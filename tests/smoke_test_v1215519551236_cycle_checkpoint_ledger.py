import copy, hashlib, json
from zoeos_integration.cycle_checkpoint_ledger import CycleCheckpointLedger, CycleCheckpointLedgerError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
plan={"schema_version":1,"component_version":"1.21.5.5.19.55.12.35","record_kind":"zoeos_self_improvement_cycle_plan","source_learning_summary_fingerprint":"1"*64,"source_kind":"executor_outcome_learning","observed_success_count":2,"observed_failure_count":1,"learned_rules":["retain_declared_tests"],"next_step_guidance":"inspect first","stages":[{"order":1,"stage":"inspect_project_state","requires_previous_stage_success":False,"stop_on_validation_failure":True,"mutates_project":False},{"order":2,"stage":"prepare_bounded_candidates","requires_previous_stage_success":True,"stop_on_validation_failure":True,"mutates_project":False}],"stage_count":2,"cycle_invariants":["inspect_before_proposing"],"required_next_action":"inspect_project_state","planning_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
plan["self_improvement_cycle_fingerprint"]=h(plan)
g=CycleCheckpointLedger(); n=0
ledger=g.start(plan,component_version="1.21.5.5.19.55.12.36"); assert g.verify(ledger); n+=1
ledger=g.record(ledger,stage_order=1,stage_name="inspect_project_state",result_fingerprint="2"*64,success=True); assert ledger["next_stage_order"]==2 and g.verify(ledger); n+=1
try: g.record(ledger,stage_order=1,stage_name="wrong",result_fingerprint="3"*64,success=True); raise AssertionError()
except CycleCheckpointLedgerError: n+=1
done=g.record(ledger,stage_order=2,stage_name="prepare_bounded_candidates",result_fingerprint="4"*64,success=True); assert done["cycle_complete"] is True and done["next_stage_order"] is None; n+=1
bad=g.start(plan,component_version="x"); stopped=g.record(bad,stage_order=1,stage_name="inspect_project_state",result_fingerprint="5"*64,success=False); assert stopped["cycle_stopped"] is True and stopped["next_stage_order"] is None; n+=1
tam=copy.deepcopy(done); tam["completed_stage_count"]=99; assert not g.verify(tam); n+=1
print(f"PASS: {n} checks")
