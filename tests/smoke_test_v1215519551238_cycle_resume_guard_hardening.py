import copy
import hashlib
import json

from zoeos_integration.cycle_resume_guard import (
    CycleResumeGuard,
    CycleResumeGuardError,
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


def ledger(checkpoints=None, stage_count=3, stopped=False, complete=False, next_stage=None):
    checkpoints = list(checkpoints or [])
    if next_stage is None and not stopped and not complete:
        next_stage = len(checkpoints) + 1
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.36",
        "record_kind": "zoeos_self_improvement_cycle_ledger",
        "source_cycle_fingerprint": "1" * 64,
        "stage_count": stage_count,
        "checkpoints": checkpoints,
        "completed_stage_count": len(checkpoints),
        "next_stage_order": next_stage,
        "cycle_stopped": stopped,
        "cycle_complete": complete,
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


def cp(order, success=True):
    return {
        "stage_order": order,
        "stage_name": f"stage-{order}",
        "result_fingerprint": str(order) * 64,
        "success": success,
    }


def snapshot(clean=True):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.19",
        "record_kind": "zoeos_project_state_snapshot",
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "working_tree_clean": clean,
        "file_count": 2,
        "files": [
            {"path": "a.py", "bytes": 10, "sha256": "a" * 64},
            {"path": "tests/smoke.py", "bytes": 20, "sha256": "b" * 64},
        ],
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


guard = CycleResumeGuard()
checks = 0

active = ledger([cp(1)], next_stage=2)
decision = guard.evaluate(active, snapshot(), component_version="1.21.5.5.19.55.12.38")
assert decision["resume_allowed"] is True
assert decision["next_stage_order"] == 2
checks += 1

assert guard.verify(decision)
checks += 1

fresh = ledger([], next_stage=1)
assert guard.evaluate(fresh, snapshot(), component_version="x")["resume_allowed"] is True
checks += 1

stopped = ledger([cp(1, False)], stopped=True, next_stage=None)
blocked = guard.evaluate(stopped, snapshot(), component_version="x")
assert blocked["resume_allowed"] is False
assert "cycle_already_stopped" in blocked["blockers"]
checks += 1

complete = ledger([cp(1), cp(2), cp(3)], complete=True, next_stage=None)
blocked = guard.evaluate(complete, snapshot(), component_version="x")
assert blocked["resume_allowed"] is False
assert "cycle_already_complete" in blocked["blockers"]
checks += 1

bad_next = ledger([cp(1)], next_stage=3)
try:
    guard.evaluate(bad_next, snapshot(), component_version="x")
    raise AssertionError("inconsistent next_stage_order accepted")
except CycleResumeGuardError:
    checks += 1

bad_failure = ledger([cp(1, False), cp(2, True)], stopped=True, next_stage=None)
try:
    guard.evaluate(bad_failure, snapshot(), component_version="x")
    raise AssertionError("checkpoint after failure accepted")
except CycleResumeGuardError:
    checks += 1

bad_complete = ledger([cp(1), cp(2)], stage_count=3, complete=True, next_stage=None)
try:
    guard.evaluate(bad_complete, snapshot(), component_version="x")
    raise AssertionError("premature completion accepted")
except CycleResumeGuardError:
    checks += 1

dirty = snapshot(clean=False)
dirty["snapshot_fingerprint"] = h({
    k: v for k, v in dirty.items() if k != "snapshot_fingerprint"
})
try:
    guard.evaluate(active, dirty, component_version="x")
    raise AssertionError("dirty snapshot accepted")
except CycleResumeGuardError:
    checks += 1

tampered_snapshot = snapshot()
tampered_snapshot["head_sha"] = "b" * 40
try:
    guard.evaluate(active, tampered_snapshot, component_version="x")
    raise AssertionError("tampered snapshot accepted")
except CycleResumeGuardError:
    checks += 1

tampered_decision = copy.deepcopy(decision)
tampered_decision["next_stage_order"] = 3
assert not guard.verify(tampered_decision)
checks += 1

print(f"PASS: {checks} checks")
