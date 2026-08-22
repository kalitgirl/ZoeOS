import copy
import hashlib
import json

from zoeos_integration.self_improvement_cycle_planner import (
    SelfImprovementCyclePlanner,
    SelfImprovementCyclePlannerError,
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


def learning():
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.34",
        "record_kind": "zoeos_verified_evolution_learning_summary",
        "entry_count": 3,
        "success_count": 2,
        "failure_count": 1,
        "reusable_rules": [
            "retain_declared_tests",
            "require_failure_reinspection",
        ],
        "source_entry_fingerprints": ["1"*64, "2"*64, "3"*64],
        "observed_files": ["zoeos_integration/example.py"],
        "observed_tests": ["python3 tests/smoke_example.py"],
        "ranked_rules": [
            {"rule": "retain_declared_tests", "count": 2},
            {"rule": "require_failure_reinspection", "count": 1},
        ],
        "next_step_guidance": (
            "Preserve bounded scope and inspect failures before reuse."
        ),
        "source_kind": "executor_outcome_learning",
        "learning_only": True,
        "execution_authorized": False,
        "code_modified": False,
        "repository_action_performed": False,
        "network_action_performed": False,
        "project_command_executed": False,
    }
    value["learning_summary_fingerprint"] = h(value)
    return value


planner = SelfImprovementCyclePlanner()
checks = 0
summary = learning()

plan = planner.build(
    summary,
    component_version="1.21.5.5.19.55.12.35",
)
assert plan["required_next_action"] == "inspect_project_state"
assert plan["stage_count"] == 9
checks += 1

assert plan["stages"][0]["stage"] == "inspect_project_state"
assert plan["stages"][-1]["stage"] == "learn_from_verified_executor_outcome"
checks += 1

assert planner.verify(plan)
checks += 1

tampered_summary = copy.deepcopy(summary)
tampered_summary["failure_count"] = 2
try:
    planner.build(tampered_summary, component_version="x")
    raise AssertionError("tampered learning summary accepted")
except SelfImprovementCyclePlannerError:
    checks += 1

duplicate_sources = copy.deepcopy(summary)
duplicate_sources["source_entry_fingerprints"] = ["1"*64, "1"*64, "3"*64]
duplicate_sources["learning_summary_fingerprint"] = h({
    k: v
    for k, v in duplicate_sources.items()
    if k != "learning_summary_fingerprint"
})
try:
    planner.build(duplicate_sources, component_version="x")
    raise AssertionError("duplicate source fingerprints accepted")
except SelfImprovementCyclePlannerError:
    checks += 1

tampered_plan = copy.deepcopy(plan)
tampered_plan["stages"][0]["mutates_project"] = True
assert not planner.verify(tampered_plan)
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
