import copy
import hashlib
import json

from zoeos_integration.execution_plan_builder import (
    ExecutionPlanBuilder,
    ExecutionPlanBuilderError,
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


def binding():
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.29",
        "record_kind": "zoeos_selected_candidate_binding_decision",
        "selected_safe_candidate_fingerprint": "1"*64,
        "selected_candidate_fingerprint": "2"*64,
        "snapshot_fingerprint": "3"*64,
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a"*40,
        "selected_candidate_id": "small",
        "files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke_example.py"],
        "rollback": "Remove additive files.",
        "rules_applied": ["preserve snapshot binding"],
        "ready_for_execution_planning": True,
        "blockers": [],
        "required_next_action": "prepare_execution_plan",
        "binding_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["selected_candidate_binding_fingerprint"] = h(value)
    return value


builder = ExecutionPlanBuilder()
checks = 0

b = binding()
plan = builder.build(b, component_version="1.21.5.5.19.55.12.30")
assert plan["record_kind"] == "zoeos_prepared_execution_plan"
assert plan["requires_external_executor"] is True
checks += 1

assert builder.verify(plan)
checks += 1

assert [step["action"] for step in plan["steps"]] == [
    "confirm_bound_snapshot",
    "prepare_declared_file_changes",
    "run_declared_validation_after_external_execution",
    "apply_declared_rollback_if_validation_fails",
]
checks += 1

assert all(step["mutates_project"] is False for step in plan["steps"])
checks += 1

blocked = binding()
blocked["ready_for_execution_planning"] = False
blocked["blockers"] = ["snapshot_changed"]
blocked["required_next_action"] = "reinspect_and_reselect_candidate"
blocked["selected_candidate_binding_fingerprint"] = h({
    k: v for k, v in blocked.items()
    if k != "selected_candidate_binding_fingerprint"
})
try:
    builder.build(blocked, component_version="x")
    raise AssertionError("blocked binding accepted")
except ExecutionPlanBuilderError:
    checks += 1

tampered = copy.deepcopy(b)
tampered["head_sha"] = "b"*40
try:
    builder.build(tampered, component_version="x")
    raise AssertionError("tampered binding accepted")
except ExecutionPlanBuilderError:
    checks += 1

tampered_plan = copy.deepcopy(plan)
tampered_plan["steps"][1]["mutates_project"] = True
assert not builder.verify(tampered_plan)
checks += 1

assert all(
    plan[key] is False
    for key in (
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
