import copy
import hashlib
import json

from zoeos_integration.stage_result_checkpoint_adapter import (
    StageResultCheckpointAdapter,
    StageResultCheckpointAdapterError,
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


RESULTS = [
    ("zoeos_project_state_snapshot", "snapshot_fingerprint"),
    ("zoeos_candidate_generation_request", "candidate_generation_request_fingerprint"),
    ("zoeos_validated_candidate_set", "validated_candidate_set_fingerprint"),
    ("zoeos_selected_safe_candidate", "selected_safe_candidate_fingerprint"),
    ("zoeos_selected_candidate_binding_decision", "selected_candidate_binding_fingerprint"),
    ("zoeos_prepared_execution_plan", "execution_plan_fingerprint"),
    ("zoeos_execution_plan_preflight_decision", "execution_plan_preflight_fingerprint"),
    ("zoeos_external_executor_request", "external_executor_request_fingerprint"),
    ("zoeos_executor_outcome_learning", "learning_fingerprint"),
]


def contract(kind, order=1, name="inspect_project_state"):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.44",
        "record_kind": "zoeos_stage_input_contract",
        "source_cycle_plan_fingerprint": "1" * 64,
        "source_resume_stage_dispatch_fingerprint": "2" * 64,
        "source_cycle_ledger_fingerprint": "3" * 64,
        "snapshot_fingerprint": "4" * 64,
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "stage_order": order,
        "stage_name": name,
        "handler_component": "ExampleHandler",
        "required_inputs": ["input"],
        "expected_result_kind": kind,
        "result_requirements": {
            "must_be_fingerprint_valid": True,
            "must_be_recorded_in_checkpoint_ledger": True,
            "must_match_stage_order": True,
            "must_stop_cycle_on_failure": True,
            "must_not_skip_next_stage_validation": True,
        },
        "required_next_action": "prepare_declared_stage_inputs",
        "contract_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["stage_input_contract_fingerprint"] = h(value)
    return value


def result(kind, fp_field):
    value = {
        "schema_version": 1,
        "record_kind": kind,
        "payload": "verified-stage-result",
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value[fp_field] = h(value)
    return value


adapter = StageResultCheckpointAdapter()
checks = 0

for index, (kind, fp_field) in enumerate(RESULTS, start=1):
    c = contract(kind, order=index, name=f"stage-{index}")
    r = result(kind, fp_field)
    checkpoint = adapter.adapt(
        c,
        r,
        component_version="1.21.5.5.19.55.12.45",
        success=True,
    )
    assert checkpoint["result_fingerprint"] == r[fp_field]
    assert checkpoint["ledger_record"]["stage_order"] == index
    assert adapter.verify(checkpoint)
checks += 1

c = contract("zoeos_external_executor_request", order=8, name="prepare_external_executor_request")
r = result("zoeos_external_executor_request", "external_executor_request_fingerprint")
failed = adapter.adapt(c, r, component_version="x", success=False)
assert failed["required_next_action"] == "record_checkpoint_and_stop_cycle"
assert failed["ledger_record"]["success"] is False
checks += 1

wrong = result("zoeos_project_state_snapshot", "snapshot_fingerprint")
try:
    adapter.adapt(c, wrong, component_version="x")
    raise AssertionError("wrong result kind accepted")
except StageResultCheckpointAdapterError:
    checks += 1

tampered_result = result("zoeos_external_executor_request", "external_executor_request_fingerprint")
tampered_result["payload"] = "changed"
try:
    adapter.adapt(c, tampered_result, component_version="x")
    raise AssertionError("tampered result accepted")
except StageResultCheckpointAdapterError:
    checks += 1

elevated = result("zoeos_external_executor_request", "external_executor_request_fingerprint")
elevated["push_authorized"] = True
elevated["external_executor_request_fingerprint"] = h({
    k: v for k, v in elevated.items()
    if k != "external_executor_request_fingerprint"
})
try:
    adapter.adapt(c, elevated, component_version="x")
    raise AssertionError("authority-elevated result accepted")
except StageResultCheckpointAdapterError:
    checks += 1

tampered_checkpoint = copy.deepcopy(failed)
tampered_checkpoint["ledger_record"]["stage_order"] = 9
tampered_checkpoint["stage_result_checkpoint_fingerprint"] = h({
    k: v for k, v in tampered_checkpoint.items()
    if k != "stage_result_checkpoint_fingerprint"
})
assert not adapter.verify(tampered_checkpoint)
checks += 1

print(f"PASS: {checks} checks")
