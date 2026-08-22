import copy
import hashlib
import json

from zoeos_integration.bound_plan_reuse_learning_hook import (
    BoundPlanReuseLearningHook,
    BoundPlanReuseLearningHookError,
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


def decision(can_reuse=True, blockers=None):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.21",
        "record_kind": "zoeos_bound_plan_reuse_decision",
        "candidate_id": "candidate-small",
        "safe_step_proposal_fingerprint": "1" * 64,
        "baseline_snapshot_fingerprint": "2" * 64,
        "current_snapshot_fingerprint": "3" * 64,
        "drift_decision_fingerprint": "4" * 64,
        "can_reuse_bound_plan": can_reuse,
        "required_next_action": (
            "reuse_bound_plan"
            if can_reuse
            else "invalidate_and_prepare_new_safe_step"
        ),
        "blockers": list(blockers or []),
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
    value["bound_plan_reuse_fingerprint"] = h(value)
    return value


hook = BoundPlanReuseLearningHook()
checks = 0

r = hook.learn(
    decision(True),
    component_version="1.21.5.5.19.55.12.22",
)
assert r["outcome"] == "reused"
assert (r["success_delta"], r["failure_delta"]) == (1, 0)
checks += 1

assert hook.verify(r)
checks += 1

blocked = hook.learn(
    decision(
        False,
        [
            "head_sha_changed",
            "project_files_changed",
            "current_working_tree_not_clean",
        ],
    ),
    component_version="1.21.5.5.19.55.12.22",
)
assert blocked["outcome"] == "invalidated"
assert (blocked["success_delta"], blocked["failure_delta"]) == (0, 1)
assert "rebuild the safe-step proposal after tracked project files change" in blocked["reusable_lessons"]
checks += 1

tampered = decision(True)
tampered["candidate_id"] = "changed"
try:
    hook.learn(tampered, component_version="x")
    raise AssertionError("tampered decision accepted")
except BoundPlanReuseLearningHookError:
    checks += 1

bad = decision(False, [])
bad["bound_plan_reuse_fingerprint"] = h({
    k: v for k, v in bad.items()
    if k != "bound_plan_reuse_fingerprint"
})
try:
    hook.learn(bad, component_version="x")
    raise AssertionError("invalidated decision without blockers accepted")
except BoundPlanReuseLearningHookError:
    checks += 1

tampered_record = copy.deepcopy(blocked)
tampered_record["failure_delta"] = 0
assert not hook.verify(tampered_record)
checks += 1

assert all(
    r[key] is False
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
