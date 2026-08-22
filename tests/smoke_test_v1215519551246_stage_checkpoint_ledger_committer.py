import copy
import hashlib
import json

from zoeos_integration.cycle_checkpoint_ledger import CycleCheckpointLedger
from zoeos_integration.stage_checkpoint_ledger_committer import (
    StageCheckpointLedgerCommitter,
    StageCheckpointLedgerCommitterError,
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


def plan(stage_count=2):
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
        "learned_rules": ["bounded"],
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


def checkpoint(ledger, stage_order=1, success=True, stage_name=None):
    stage_name = stage_name or f"stage-{stage_order}"
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.45",
        "record_kind": "zoeos_cycle_stage_result_checkpoint",
        "source_stage_input_contract_fingerprint": "1" * 64,
        "source_cycle_plan_fingerprint": ledger["source_cycle_fingerprint"],
        "source_cycle_ledger_fingerprint": ledger["cycle_ledger_fingerprint"],
        "snapshot_fingerprint": "2" * 64,
        "stage_order": stage_order,
        "stage_name": stage_name,
        "result_kind": "zoeos_project_state_snapshot",
        "result_fingerprint_field": "snapshot_fingerprint",
        "result_fingerprint": "3" * 64,
        "success": success,
        "ledger_record": {
            "stage_order": stage_order,
            "stage_name": stage_name,
            "result_fingerprint": "3" * 64,
            "success": success,
        },
        "required_next_action": (
            "record_checkpoint_and_continue_validation"
            if success
            else "record_checkpoint_and_stop_cycle"
        ),
        "checkpoint_adapter_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["stage_result_checkpoint_fingerprint"] = h(value)
    return value


committer = StageCheckpointLedgerCommitter()
checks = 0

p = plan()
ledger = CycleCheckpointLedger().start(
    p, component_version="1.21.5.5.19.55.12.36"
)
cp1 = checkpoint(ledger, 1, True)
receipt = committer.commit(
    ledger, cp1, component_version="1.21.5.5.19.55.12.46"
)
assert receipt["completed_stage_count"] == 1
assert receipt["next_stage_order"] == 2
assert committer.verify(receipt)
checks += 1

updated = receipt["updated_ledger"]
cp2 = checkpoint(updated, 2, True)
done = committer.commit(
    updated, cp2, component_version="1.21.5.5.19.55.12.46"
)
assert done["cycle_complete"] is True
assert done["next_stage_order"] is None
assert committer.verify(done)
checks += 1

try:
    committer.commit(updated, cp1, component_version="x")
    raise AssertionError("replayed checkpoint accepted")
except StageCheckpointLedgerCommitterError:
    checks += 1

other_ledger = CycleCheckpointLedger().start(
    p, component_version="other"
)
other_cp = checkpoint(other_ledger, 1, True)
try:
    committer.commit(ledger, other_cp, component_version="x")
    raise AssertionError("foreign-ledger checkpoint accepted")
except StageCheckpointLedgerCommitterError:
    checks += 1

bad_order = checkpoint(ledger, 2, True)
try:
    committer.commit(ledger, bad_order, component_version="x")
    raise AssertionError("out-of-order checkpoint accepted")
except StageCheckpointLedgerCommitterError:
    checks += 1

failure_ledger = CycleCheckpointLedger().start(
    p, component_version="failure-test"
)
failed_cp = checkpoint(failure_ledger, 1, False)
failed_receipt = committer.commit(
    failure_ledger,
    failed_cp,
    component_version="x",
)
assert failed_receipt["cycle_stopped"] is True
assert failed_receipt["next_stage_order"] is None
assert committer.verify(failed_receipt)
checks += 1

tampered = copy.deepcopy(receipt)
tampered["next_stage_order"] = 9
assert not committer.verify(tampered)
checks += 1

assert all(
    receipt[k] is False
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
