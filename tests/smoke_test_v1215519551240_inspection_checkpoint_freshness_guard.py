import copy
import hashlib
import json

from zoeos_integration.inspection_checkpoint_freshness_guard import (
    InspectionCheckpointFreshnessGuard,
    InspectionCheckpointFreshnessGuardError,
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


def snapshot(head="a"*40, extra=False):
    files = [{"path": "a.py", "bytes": 10, "sha256": "a"*64}]
    if extra:
        files.append({"path": "b.py", "bytes": 20, "sha256": "b"*64})
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.19",
        "record_kind": "zoeos_project_state_snapshot",
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": head,
        "working_tree_clean": True,
        "file_count": len(files),
        "files": files,
        "inspection_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["snapshot_fingerprint"] = h(value)
    return value


def plan():
    stages = [
        {"order": 1, "stage": "inspect_project_state", "requires_previous_stage_success": False, "stop_on_validation_failure": True, "mutates_project": False},
        {"order": 2, "stage": "prepare_bounded_candidates", "requires_previous_stage_success": True, "stop_on_validation_failure": True, "mutates_project": False},
        {"order": 3, "stage": "validate_candidate_set", "requires_previous_stage_success": True, "stop_on_validation_failure": True, "mutates_project": False},
    ]
    value = {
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
    value["self_improvement_cycle_fingerprint"] = h(value)
    return value


def ledger(plan_fp, inspection_fp, stage_name="inspect_project_state", success=True):
    checkpoints = [{
        "stage_order": 1,
        "stage_name": stage_name,
        "result_fingerprint": inspection_fp,
        "success": success,
    }]
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.36",
        "record_kind": "zoeos_self_improvement_cycle_ledger",
        "source_cycle_fingerprint": plan_fp,
        "stage_count": 3,
        "checkpoints": checkpoints,
        "completed_stage_count": 1,
        "next_stage_order": 2 if success else None,
        "cycle_stopped": not success,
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
    value["cycle_ledger_fingerprint"] = h(value)
    return value


guard = InspectionCheckpointFreshnessGuard()
checks = 0
p = plan()
s1 = snapshot()
l = ledger(p["self_improvement_cycle_fingerprint"], s1["snapshot_fingerprint"])

decision = guard.evaluate(p, l, s1, component_version="1.21.5.5.19.55.12.40")
assert decision["fresh_for_resume"] is True
assert decision["required_next_action"] == "continue_from_checkpointed_stage"
checks += 1

assert guard.verify(decision)
checks += 1

s2 = snapshot(head="b"*40)
stale = guard.evaluate(p, l, s2, component_version="x")
assert stale["fresh_for_resume"] is False
assert "project_state_changed_since_inspection" in stale["blockers"]
assert stale["required_next_action"] == "restart_cycle_with_fresh_project_inspection"
checks += 1

s3 = snapshot(extra=True)
stale_files = guard.evaluate(p, l, s3, component_version="x")
assert "project_state_changed_since_inspection" in stale_files["blockers"]
checks += 1

wrong_stage = ledger(
    p["self_improvement_cycle_fingerprint"],
    s1["snapshot_fingerprint"],
    stage_name="prepare_bounded_candidates",
)
bad = guard.evaluate(p, wrong_stage, s1, component_version="x")
assert "stage_one_checkpoint_is_not_project_inspection" in bad["blockers"]
assert "inspection_checkpoint_required_before_later_stage" in bad["blockers"]
checks += 1

failed = ledger(
    p["self_improvement_cycle_fingerprint"],
    s1["snapshot_fingerprint"],
    success=False,
)
blocked = guard.evaluate(p, failed, s1, component_version="x")
assert "project_inspection_checkpoint_not_successful" in blocked["blockers"]
checks += 1

wrong_plan = copy.deepcopy(p)
wrong_plan["stages"][0]["stage"] = "prepare_bounded_candidates"
wrong_plan["self_improvement_cycle_fingerprint"] = h({
    k:v for k,v in wrong_plan.items() if k != "self_improvement_cycle_fingerprint"
})
try:
    guard.evaluate(wrong_plan, l, s1, component_version="x")
    raise AssertionError("plan without inspection stage one accepted")
except InspectionCheckpointFreshnessGuardError:
    checks += 1

tampered = copy.deepcopy(decision)
tampered["current_snapshot_fingerprint"] = "f"*64
assert not guard.verify(tampered)
checks += 1

assert all(
    decision[k] is False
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
