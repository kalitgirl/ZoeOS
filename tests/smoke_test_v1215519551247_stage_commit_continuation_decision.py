import copy
import hashlib
import json

from zoeos_integration.stage_commit_continuation_decision import (
    StageCommitContinuationDecisionBuilder,
    StageCommitContinuationDecisionError,
)


def h(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def plan(stage_count=3):
    stages=[{"order":i,"stage":f"stage-{i}","requires_previous_stage_success":i>1,"stop_on_validation_failure":True,"mutates_project":False} for i in range(1,stage_count+1)]
    v={"schema_version":1,"component_version":"1.21.5.5.19.55.12.35","record_kind":"zoeos_self_improvement_cycle_plan","source_learning_summary_fingerprint":"9"*64,"source_kind":"executor_outcome_learning","observed_success_count":1,"observed_failure_count":0,"learned_rules":["bounded"],"next_step_guidance":"inspect first","stages":stages,"stage_count":stage_count,"cycle_invariants":["inspect_before_proposing"],"required_next_action":"inspect_project_state","planning_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
    v["self_improvement_cycle_fingerprint"]=h(v); return v


def receipt(p, stage_order=1, success=True):
    complete=success and stage_order==p["stage_count"]; stopped=not success; next_order=None if complete or stopped else stage_order+1
    checkpoints=[{"stage_order":i,"stage_name":f"stage-{i}","result_fingerprint":str(i)*64,"success":True} for i in range(1,stage_order)]
    checkpoints.append({"stage_order":stage_order,"stage_name":f"stage-{stage_order}","result_fingerprint":str(stage_order)*64,"success":success})
    ledger={"schema_version":1,"component_version":"1.21.5.5.19.55.12.36","record_kind":"zoeos_self_improvement_cycle_ledger","source_cycle_fingerprint":p["self_improvement_cycle_fingerprint"],"stage_count":p["stage_count"],"checkpoints":checkpoints,"completed_stage_count":len(checkpoints),"next_stage_order":next_order,"ledger_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False,"cycle_stopped":stopped,"cycle_complete":complete}
    ledger["cycle_ledger_fingerprint"]=h(ledger)
    v={"schema_version":1,"component_version":"1.21.5.5.19.55.12.46","record_kind":"zoeos_stage_checkpoint_commit_receipt","source_stage_checkpoint_fingerprint":"a"*64,"previous_cycle_ledger_fingerprint":"b"*64,"updated_cycle_ledger_fingerprint":ledger["cycle_ledger_fingerprint"],"source_cycle_plan_fingerprint":p["self_improvement_cycle_fingerprint"],"stage_order":stage_order,"stage_name":f"stage-{stage_order}","result_fingerprint":str(stage_order)*64,"success":success,"completed_stage_count":len(checkpoints),"next_stage_order":next_order,"cycle_stopped":stopped,"cycle_complete":complete,"updated_ledger":ledger,"commit_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
    v["stage_checkpoint_commit_fingerprint"]=h(v); return v


b=StageCommitContinuationDecisionBuilder(); p=plan(); checks=0
r1=receipt(p,1,True); d1=b.decide(p,r1,component_version="1.21.5.5.19.55.12.47")
assert d1["continuation_mode"]=="continue" and d1["next_stage_order"]==2 and d1["next_stage_name"]=="stage-2" and b.verify(d1); checks+=1
r3=receipt(p,3,True); d3=b.decide(p,r3,component_version="x")
assert d3["continuation_mode"]=="complete" and d3["required_next_action"]=="summarize_verified_cycle_outcome" and b.verify(d3); checks+=1
rf=receipt(p,2,False); df=b.decide(p,rf,component_version="x")
assert df["continuation_mode"]=="failure" and df["required_next_action"]=="reinspect_failed_stage_before_new_cycle" and b.verify(df); checks+=1
other=plan(); other["next_step_guidance"]="changed"; other["self_improvement_cycle_fingerprint"]=h({k:v for k,v in other.items() if k!="self_improvement_cycle_fingerprint"})
try: b.decide(other,r1,component_version="x"); raise AssertionError("foreign plan accepted")
except StageCommitContinuationDecisionError: checks+=1
skipped=copy.deepcopy(r1); skipped["next_stage_order"]=3; skipped["updated_ledger"]["next_stage_order"]=3; skipped["updated_ledger"]["cycle_ledger_fingerprint"]=h({k:v for k,v in skipped["updated_ledger"].items() if k!="cycle_ledger_fingerprint"}); skipped["updated_cycle_ledger_fingerprint"]=skipped["updated_ledger"]["cycle_ledger_fingerprint"]; skipped["stage_checkpoint_commit_fingerprint"]=h({k:v for k,v in skipped.items() if k!="stage_checkpoint_commit_fingerprint"})
try: b.decide(p,skipped,component_version="x"); raise AssertionError("skipped stage accepted")
except StageCommitContinuationDecisionError: checks+=1
tampered=copy.deepcopy(d1); tampered["next_stage_name"]="stage-3"; assert not b.verify(tampered); checks+=1
assert all(d1[k] is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized")); checks+=1
print(f"PASS: {checks} checks")
