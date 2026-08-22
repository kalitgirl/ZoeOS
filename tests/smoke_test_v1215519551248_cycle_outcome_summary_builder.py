import copy
import hashlib
import json

from zoeos_integration.cycle_outcome_summary_builder import (
    CycleOutcomeSummaryBuilder,
    CycleOutcomeSummaryBuilderError,
)


def h(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()


def plan(stage_count=3):
    stages = [
        {
            "order": i,
            "stage": f"stage-{i}",
            "requires_previous_stage_success": i > 1,
            "stop_on_validation_failure": True,
            "mutates_project": False,
        }
        for i in range(1, stage_count + 1)
    ]
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.35",
        "record_kind": "zoeos_self_improvement_cycle_plan",
        "source_learning_summary_fingerprint": "9" * 64,
        "source_kind": "executor_outcome_learning",
        "observed_success_count": 1,
        "observed_failure_count": 0,
        "learned_rules": ["retain_declared_tests", "preserve_snapshot_binding"],
        "next_step_guidance": "inspect first",
        "stages": stages,
        "stage_count": stage_count,
        "cycle_invariants": ["inspect_before_proposing"],
        "required_next_action": "inspect_project_state",
        "planning_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["self_improvement_cycle_fingerprint"] = h(value)
    return value


def ledger(p):
    checkpoints = [
        {
            "stage_order": i,
            "stage_name": f"stage-{i}",
            "result_fingerprint": str(i) * 64,
            "success": True,
        }
        for i in range(1, p["stage_count"] + 1)
    ]
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.36",
        "record_kind": "zoeos_self_improvement_cycle_ledger",
        "source_cycle_fingerprint": p["self_improvement_cycle_fingerprint"],
        "stage_count": p["stage_count"],
        "checkpoints": checkpoints,
        "completed_stage_count": p["stage_count"],
        "next_stage_order": None,
        "ledger_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
        "cycle_stopped": False,
        "cycle_complete": True,
    }
    value["cycle_ledger_fingerprint"] = h(value)
    return value


def completion(p, l):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.47",
        "record_kind": "zoeos_stage_commit_continuation_decision",
        "source_stage_checkpoint_commit_fingerprint": "a" * 64,
        "source_cycle_plan_fingerprint": p["self_improvement_cycle_fingerprint"],
        "updated_cycle_ledger_fingerprint": l["cycle_ledger_fingerprint"],
        "committed_stage_order": p["stage_count"],
        "committed_stage_name": f"stage-{p['stage_count']}",
        "completed_stage_count": p["stage_count"],
        "continuation_mode": "complete",
        "next_stage_order": None,
        "next_stage_name": None,
        "cycle_stopped": False,
        "cycle_complete": True,
        "required_next_action": "summarize_verified_cycle_outcome",
        "orchestration_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["stage_commit_continuation_fingerprint"] = h(value)
    return value


builder = CycleOutcomeSummaryBuilder()
checks = 0
p = plan()
l = ledger(p)
c = completion(p, l)

summary = builder.build(
    p,
    c,
    l,
    component_version="1.21.5.5.19.55.12.48",
)
assert summary["all_stages_successful"] is True
assert summary["stage_count"] == 3
assert summary["completed_stage_count"] == 3
checks += 1

assert summary["learned_rules_carried_forward"] == [
    "preserve_snapshot_binding",
    "retain_declared_tests",
]
checks += 1

assert builder.verify(summary)
checks += 1

incomplete = copy.deepcopy(l)
incomplete["cycle_complete"] = False
incomplete["next_stage_order"] = 3
incomplete["checkpoints"] = incomplete["checkpoints"][:2]
incomplete["completed_stage_count"] = 2
incomplete["cycle_ledger_fingerprint"] = h({
    k: v for k, v in incomplete.items() if k != "cycle_ledger_fingerprint"
})
try:
    builder.build(p, c, incomplete, component_version="x")
    raise AssertionError("incomplete ledger accepted")
except CycleOutcomeSummaryBuilderError:
    checks += 1

other_plan = plan()
other_plan["next_step_guidance"] = "changed"
other_plan["self_improvement_cycle_fingerprint"] = h({
    k: v for k, v in other_plan.items()
    if k != "self_improvement_cycle_fingerprint"
})
try:
    builder.build(other_plan, c, l, component_version="x")
    raise AssertionError("foreign-plan completion accepted")
except CycleOutcomeSummaryBuilderError:
    checks += 1

wrong_stage = copy.deepcopy(l)
wrong_stage["checkpoints"][1]["stage_name"] = "invented-stage"
wrong_stage["cycle_ledger_fingerprint"] = h({
    k: v for k, v in wrong_stage.items()
    if k != "cycle_ledger_fingerprint"
})
wrong_completion = completion(p, wrong_stage)
try:
    builder.build(p, wrong_completion, wrong_stage, component_version="x")
    raise AssertionError("wrong checkpoint stage name accepted")
except CycleOutcomeSummaryBuilderError:
    checks += 1

tampered = copy.deepcopy(summary)
tampered["completed_stage_count"] = 2
assert not builder.verify(tampered)
checks += 1

assert all(
    summary[k] is False
    for k in (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
        "project_command_authorized",
        "push_authorized",
        "merge_authorized",
        "release_authorized",
        "promotion_authorized",
    )
)
checks += 1

print(f"PASS: {checks} checks")
