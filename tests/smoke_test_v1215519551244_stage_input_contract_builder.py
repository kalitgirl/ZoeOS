import copy
import hashlib
import json

from zoeos_integration.stage_input_contract_builder import (
    StageInputContractBuilder,
    StageInputContractBuilderError,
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


STAGES = [
    "inspect_project_state",
    "prepare_bounded_candidates",
    "validate_candidate_set",
    "select_lowest_risk_candidate",
    "bind_candidate_to_current_snapshot",
    "prepare_non_executing_plan",
    "preflight_plan_against_fresh_snapshot",
    "prepare_external_executor_request",
    "learn_from_verified_executor_outcome",
]


def plan():
    stages = [
        {
            "order": i,
            "stage": name,
            "requires_previous_stage_success": i > 1,
            "stop_on_validation_failure": True,
            "mutates_project": False,
        }
        for i, name in enumerate(STAGES, start=1)
    ]
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.35",
        "record_kind": "zoeos_self_improvement_cycle_plan",
        "source_learning_summary_fingerprint": "9" * 64,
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
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["self_improvement_cycle_fingerprint"] = h(value)
    return value


def dispatch(plan_fp, completed=1, stage_order=2, stage_name="prepare_bounded_candidates"):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.43",
        "record_kind": "zoeos_resume_stage_dispatch_packet",
        "source_resume_evidence_bundle_fingerprint": "1" * 64,
        "source_cycle_plan_fingerprint": plan_fp,
        "source_cycle_ledger_fingerprint": "2" * 64,
        "snapshot_fingerprint": "3" * 64,
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "completed_stage_count": completed,
        "stage_order": stage_order,
        "stage_name": stage_name,
        "dispatch_requirements": {
            "reverify_resume_bundle_before_use": True,
            "reverify_repository_branch_head_before_stage": True,
            "reverify_snapshot_before_stage": True,
            "require_stage_result_fingerprint": True,
            "record_stage_result_in_checkpoint_ledger": True,
            "stop_cycle_on_stage_failure": True,
            "do_not_skip_stage": True,
            "do_not_execute_untrusted_commands": True,
        },
        "required_next_action": "prepare_exact_stage_input",
        "dispatch_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["resume_stage_dispatch_fingerprint"] = h(value)
    return value


builder = StageInputContractBuilder()
checks = 0
p = plan()
d = dispatch(p["self_improvement_cycle_fingerprint"])

contract = builder.build(
    p,
    d,
    component_version="1.21.5.5.19.55.12.44",
)
assert contract["handler_component"] == "CandidateGenerationRequestBuilder"
assert contract["expected_result_kind"] == "zoeos_candidate_generation_request"
checks += 1

assert builder.verify(contract)
checks += 1

for index, name in enumerate(STAGES, start=1):
    completed = index - 1
    stage_dispatch = dispatch(
        p["self_improvement_cycle_fingerprint"],
        completed=completed,
        stage_order=index,
        stage_name=name,
    )
    stage_contract = builder.build(
        p,
        stage_dispatch,
        component_version="1.21.5.5.19.55.12.44",
    )
    assert builder.verify(stage_contract)
checks += 1

wrong_name = dispatch(
    p["self_improvement_cycle_fingerprint"],
    completed=1,
    stage_order=2,
    stage_name="validate_candidate_set",
)
try:
    builder.build(p, wrong_name, component_version="x")
    raise AssertionError("plan/dispatch stage-name mismatch accepted")
except StageInputContractBuilderError:
    checks += 1

wrong_plan = copy.deepcopy(p)
wrong_plan["next_step_guidance"] = "changed"
wrong_plan["self_improvement_cycle_fingerprint"] = h({
    k: v
    for k, v in wrong_plan.items()
    if k != "self_improvement_cycle_fingerprint"
})
try:
    builder.build(wrong_plan, d, component_version="x")
    raise AssertionError("dispatch bound to another plan accepted")
except StageInputContractBuilderError:
    checks += 1

tampered_dispatch = copy.deepcopy(d)
tampered_dispatch["stage_order"] = 3
try:
    builder.build(p, tampered_dispatch, component_version="x")
    raise AssertionError("tampered dispatch accepted")
except StageInputContractBuilderError:
    checks += 1

tampered_contract = copy.deepcopy(contract)
tampered_contract["handler_component"] = "UnknownHandler"
tampered_contract["stage_input_contract_fingerprint"] = h({
    k: v
    for k, v in tampered_contract.items()
    if k != "stage_input_contract_fingerprint"
})
assert not builder.verify(tampered_contract)
checks += 1

unsafe_contract = copy.deepcopy(contract)
unsafe_contract["result_requirements"]["must_stop_cycle_on_failure"] = False
unsafe_contract["stage_input_contract_fingerprint"] = h({
    k: v
    for k, v in unsafe_contract.items()
    if k != "stage_input_contract_fingerprint"
})
assert not builder.verify(unsafe_contract)
checks += 1

assert all(
    contract[key] is False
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
