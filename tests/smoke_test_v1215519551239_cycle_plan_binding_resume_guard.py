import copy
import hashlib
import json

from zoeos_integration.cycle_plan_binding_resume_guard import (
    CyclePlanBindingResumeGuard,
    CyclePlanBindingResumeGuardError,
)


def h(v):
    return hashlib.sha256(
        json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def plan():
    stages = [
        {"order": 1, "stage": "inspect_project_state", "requires_previous_stage_success": False, "stop_on_validation_failure": True, "mutates_project": False},
        {"order": 2, "stage": "prepare_bounded_candidates", "requires_previous_stage_success": True, "stop_on_validation_failure": True, "mutates_project": False},
        {"order": 3, "stage": "validate_candidate_set", "requires_previous_stage_success": True, "stop_on_validation_failure": True, "mutates_project": False},
    ]
    v = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.35",
        "record_kind": "zoeos_self_improvement_cycle_plan",
        "source_learning_summary_fingerprint": "9"*64,
        "source_kind": "executor_outcome_learning",
        "observed_success_count": 2,
        "observed_failure_count": 1,
        "learned_rules": ["retain_declared_tests"],
        "next_step_guidance": "inspect first",
        "stages": stages,
        "stage_count": len(stages),
        "cycle_invariants": ["inspect_before_proposing"],
        "required_next_action": "inspect_project_state",
        "planning_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    v["self_improvement_cycle_fingerprint"] = h(v)
    return v


def ledger(plan_fp, checkpoint_name="inspect_project_state", stopped=False):
    checkpoints = [{
        "stage_order": 1,
        "stage_name": checkpoint_name,
        "result_fingerprint": "1"*64,
        "success": not stopped,
    }]
    v = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.36",
        "record_kind": "zoeos_self_improvement_cycle_ledger",
        "source_cycle_fingerprint": plan_fp,
        "stage_count": 3,
        "checkpoints": checkpoints,
        "completed_stage_count": 1,
        "next_stage_order": None if stopped else 2,
        "cycle_stopped": stopped,
        "cycle_complete": False,
        "ledger_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    v["cycle_ledger_fingerprint"] = h(v)
    return v


def snapshot():
    v = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.19",
        "record_kind": "zoeos_project_state_snapshot",
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a"*40,
        "working_tree_clean": True,
        "file_count": 0,
        "files": [],
        "inspection_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    v["snapshot_fingerprint"] = h(v)
    return v


guard = CyclePlanBindingResumeGuard()
checks = 0
p = plan()
l = ledger(p["self_improvement_cycle_fingerprint"])
s = snapshot()

d = guard.evaluate(p, l, s, component_version="1.21.5.5.19.55.12.39")
assert d["resume_allowed"] is True
assert d["next_stage_order"] == 2
assert d["next_stage_name"] == "prepare_bounded_candidates"
checks += 1

assert guard.verify(d)
checks += 1

wrong_plan = plan()
wrong_plan["next_step_guidance"] = "changed"
wrong_plan["self_improvement_cycle_fingerprint"] = h({
    k:v for k,v in wrong_plan.items() if k != "self_improvement_cycle_fingerprint"
})
try:
    guard.evaluate(wrong_plan, l, s, component_version="x")
    raise AssertionError("ledger bound to another plan accepted")
except CyclePlanBindingResumeGuardError:
    checks += 1

wrong_name = ledger(p["self_improvement_cycle_fingerprint"], checkpoint_name="invented_stage")
try:
    guard.evaluate(p, wrong_name, s, component_version="x")
    raise AssertionError("checkpoint stage name not in plan accepted")
except CyclePlanBindingResumeGuardError:
    checks += 1

wrong_count = copy.deepcopy(l)
wrong_count["stage_count"] = 4
wrong_count["cycle_ledger_fingerprint"] = h({
    k:v for k,v in wrong_count.items() if k != "cycle_ledger_fingerprint"
})
try:
    guard.evaluate(p, wrong_count, s, component_version="x")
    raise AssertionError("stage count mismatch accepted")
except CyclePlanBindingResumeGuardError:
    checks += 1

stopped = ledger(p["self_improvement_cycle_fingerprint"], stopped=True)
blocked = guard.evaluate(p, stopped, s, component_version="x")
assert blocked["resume_allowed"] is False
assert "cycle_already_stopped" in blocked["blockers"]
checks += 1

tampered = copy.deepcopy(d)
tampered["next_stage_name"] = "validate_candidate_set"
assert not guard.verify(tampered)
checks += 1

assert all(
    d[k] is False
    for k in (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
        "push_authorized",
        "merge_authorized",
        "release_authorized",
        "promotion_authorized",
    )
)
checks += 1

print(f"PASS: {checks} checks")
