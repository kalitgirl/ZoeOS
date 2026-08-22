import copy
import hashlib
import json

from zoeos_integration.executor_outcome_learning_summary import (
    ExecutorOutcomeLearningSummaryBuilder,
    ExecutorOutcomeLearningSummaryError,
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


def record(success, seed, rules):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.33",
        "record_kind": "zoeos_executor_outcome_learning",
        "source_outcome_fingerprint": seed * 64,
        "success": success,
        "files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke_example.py"],
        "learned_rules": rules,
        "next_action": (
            "prepare_next_safe_step"
            if success
            else "reinspect_failure_before_next_candidate"
        ),
        "learning_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
    }
    value["learning_fingerprint"] = h(value)
    return value


builder = ExecutorOutcomeLearningSummaryBuilder()
checks = 0

rows = [
    record(True, "1", ["retain_declared_tests", "prefer_same_bounded_scope_when_context_matches"]),
    record(False, "2", ["require_failure_reinspection", "avoid_repeating_failed_candidate_without_new_evidence"]),
    record(True, "3", ["retain_declared_tests"]),
]

summary = builder.build(rows, component_version="1.21.5.5.19.55.12.34")
assert summary["entry_count"] == 3
assert summary["success_count"] == 2
assert summary["failure_count"] == 1
checks += 1

assert summary["ranked_rules"][0] == {"rule": "retain_declared_tests", "count": 2}
checks += 1

assert builder.verify(summary)
checks += 1

try:
    builder.build([rows[0], rows[0]], component_version="x")
    raise AssertionError("duplicate records accepted")
except ExecutorOutcomeLearningSummaryError:
    checks += 1

tampered = copy.deepcopy(rows[1])
tampered["success"] = True
try:
    builder.build([tampered], component_version="x")
    raise AssertionError("tampered learning accepted")
except ExecutorOutcomeLearningSummaryError:
    checks += 1

tampered_summary = copy.deepcopy(summary)
tampered_summary["failure_count"] = 99
assert not builder.verify(tampered_summary)
checks += 1

assert all(
    summary[key] is False
    for key in (
        "execution_authorized",
        "code_modified",
        "repository_action_performed",
        "network_action_performed",
        "project_command_executed",
    )
)
checks += 1

print(f"PASS: {checks} checks")
