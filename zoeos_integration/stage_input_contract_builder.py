from __future__ import annotations

import hashlib
import json


class StageInputContractBuilderError(ValueError):
    pass


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class StageInputContractBuilder:
    """
    Bind a verified resume-stage dispatch packet back to the exact verified cycle
    plan and produce a deterministic contract for the next stage's inputs/outputs.
    """

    AUTHORITY_FIELDS = (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
        "project_command_authorized",
        "push_authorized",
        "merge_authorized",
        "release_authorized",
        "promotion_authorized",
    )

    STAGE_CONTRACTS = {
        "inspect_project_state": {
            "handler": "SelfInspectionSnapshotBuilder",
            "required_inputs": [
                "repository identity",
                "branch",
                "exact HEAD SHA",
                "working tree clean flag",
                "file path/size/SHA-256 metadata",
            ],
            "expected_result_kind": "zoeos_project_state_snapshot",
        },
        "prepare_bounded_candidates": {
            "handler": "CandidateGenerationRequestBuilder",
            "required_inputs": [
                "fingerprint-valid candidate-generation readiness",
                "verified allowed file scope",
                "declared validation tests",
                "explicit rollback instruction",
            ],
            "expected_result_kind": "zoeos_candidate_generation_request",
        },
        "validate_candidate_set": {
            "handler": "CandidateSetValidator",
            "required_inputs": [
                "fingerprint-valid candidate-generation request",
                "generated declarative candidate set",
            ],
            "expected_result_kind": "zoeos_validated_candidate_set",
        },
        "select_lowest_risk_candidate": {
            "handler": "SafeCandidateSelector",
            "required_inputs": [
                "fingerprint-valid validated candidate set",
            ],
            "expected_result_kind": "zoeos_selected_safe_candidate",
        },
        "bind_candidate_to_current_snapshot": {
            "handler": "SelectedCandidateBindingGate",
            "required_inputs": [
                "fingerprint-valid selected candidate",
                "fresh clean project snapshot",
            ],
            "expected_result_kind": "zoeos_selected_candidate_binding_decision",
        },
        "prepare_non_executing_plan": {
            "handler": "ExecutionPlanBuilder",
            "required_inputs": [
                "fingerprint-valid selected-candidate binding",
            ],
            "expected_result_kind": "zoeos_prepared_execution_plan",
        },
        "preflight_plan_against_fresh_snapshot": {
            "handler": "ExecutionPlanPreflightGate",
            "required_inputs": [
                "fingerprint-valid execution plan",
                "fresh clean project snapshot",
            ],
            "expected_result_kind": "zoeos_execution_plan_preflight_decision",
        },
        "prepare_external_executor_request": {
            "handler": "ExternalExecutorRequestBuilder",
            "required_inputs": [
                "fingerprint-valid blocker-free execution-plan preflight",
            ],
            "expected_result_kind": "zoeos_external_executor_request",
        },
        "learn_from_verified_executor_outcome": {
            "handler": "ExecutorOutcomeLearningHook",
            "required_inputs": [
                "fingerprint-valid external executor outcome",
            ],
            "expected_result_kind": "zoeos_executor_outcome_learning",
        },
    }

    @classmethod
    def verify_cycle_plan(cls, plan):
        value = dict(plan or {})
        fp = str(value.get("self_improvement_cycle_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("self_improvement_cycle_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_self_improvement_cycle_plan":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("planning_only") is not True:
            return False

        stages = list(value.get("stages") or [])
        if value.get("stage_count") != len(stages) or not stages:
            return False
        if [stage.get("order") for stage in stages] != list(range(1, len(stages) + 1)):
            return False
        if any(not str(stage.get("stage") or "").strip() for stage in stages):
            return False
        if any(stage.get("mutates_project") is not False for stage in stages):
            return False
        if any(stage.get("stop_on_validation_failure") is not True for stage in stages):
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_dispatch(cls, dispatch):
        value = dict(dispatch or {})
        fp = str(value.get("resume_stage_dispatch_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("resume_stage_dispatch_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_resume_stage_dispatch_packet":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("dispatch_only") is not True:
            return False
        if value.get("required_next_action") != "prepare_exact_stage_input":
            return False

        completed = value.get("completed_stage_count")
        stage_order = value.get("stage_order")
        if not isinstance(completed, int) or completed < 0:
            return False
        if not isinstance(stage_order, int) or stage_order < 1:
            return False
        if stage_order != completed + 1:
            return False
        if not str(value.get("stage_name") or "").strip():
            return False

        for key in (
            "source_resume_evidence_bundle_fingerprint",
            "source_cycle_plan_fingerprint",
            "source_cycle_ledger_fingerprint",
            "snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        if len(str(value.get("head_sha") or "")) != 40:
            return False

        requirements = dict(value.get("dispatch_requirements") or {})
        for key in (
            "reverify_resume_bundle_before_use",
            "reverify_repository_branch_head_before_stage",
            "reverify_snapshot_before_stage",
            "require_stage_result_fingerprint",
            "record_stage_result_in_checkpoint_ledger",
            "stop_cycle_on_stage_failure",
            "do_not_skip_stage",
            "do_not_execute_untrusted_commands",
        ):
            if requirements.get(key) is not True:
                return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    def build(self, plan, dispatch, *, component_version):
        if not self.verify_cycle_plan(plan):
            raise StageInputContractBuilderError("cycle_plan_not_verified")
        if not self.verify_dispatch(dispatch):
            raise StageInputContractBuilderError("resume_dispatch_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise StageInputContractBuilderError("component_version_required")

        if dispatch["source_cycle_plan_fingerprint"] != plan[
            "self_improvement_cycle_fingerprint"
        ]:
            raise StageInputContractBuilderError("dispatch_plan_fingerprint_mismatch")

        stage_order = int(dispatch["stage_order"])
        stages = {int(row["order"]): str(row["stage"]) for row in plan["stages"]}
        expected_name = stages.get(stage_order)
        if expected_name is None:
            raise StageInputContractBuilderError("dispatch_stage_outside_cycle_plan")
        if expected_name != dispatch["stage_name"]:
            raise StageInputContractBuilderError("dispatch_stage_name_mismatch")

        template = self.STAGE_CONTRACTS.get(expected_name)
        if template is None:
            raise StageInputContractBuilderError(
                f"unsupported_cycle_stage:{expected_name}"
            )

        contract = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_stage_input_contract",
            "source_cycle_plan_fingerprint": plan[
                "self_improvement_cycle_fingerprint"
            ],
            "source_resume_stage_dispatch_fingerprint": dispatch[
                "resume_stage_dispatch_fingerprint"
            ],
            "source_cycle_ledger_fingerprint": dispatch[
                "source_cycle_ledger_fingerprint"
            ],
            "snapshot_fingerprint": dispatch["snapshot_fingerprint"],
            "repository_full_name": dispatch["repository_full_name"],
            "branch": dispatch["branch"],
            "head_sha": dispatch["head_sha"],
            "stage_order": stage_order,
            "stage_name": expected_name,
            "handler_component": template["handler"],
            "required_inputs": list(template["required_inputs"]),
            "expected_result_kind": template["expected_result_kind"],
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
        contract["stage_input_contract_fingerprint"] = _fingerprint(contract)
        return contract

    @classmethod
    def verify(cls, contract):
        value = dict(contract or {})
        fp = str(value.get("stage_input_contract_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_input_contract_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_stage_input_contract":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("contract_only") is not True:
            return False
        if value.get("required_next_action") != "prepare_declared_stage_inputs":
            return False
        if not isinstance(value.get("stage_order"), int) or value["stage_order"] < 1:
            return False

        stage_name = str(value.get("stage_name") or "").strip()
        expected = cls.STAGE_CONTRACTS.get(stage_name)
        if expected is None:
            return False
        if value.get("handler_component") != expected["handler"]:
            return False
        if value.get("expected_result_kind") != expected["expected_result_kind"]:
            return False
        if value.get("required_inputs") != expected["required_inputs"]:
            return False

        requirements = dict(value.get("result_requirements") or {})
        for key in (
            "must_be_fingerprint_valid",
            "must_be_recorded_in_checkpoint_ledger",
            "must_match_stage_order",
            "must_stop_cycle_on_failure",
            "must_not_skip_next_stage_validation",
        ):
            if requirements.get(key) is not True:
                return False

        for key in (
            "source_cycle_plan_fingerprint",
            "source_resume_stage_dispatch_fingerprint",
            "source_cycle_ledger_fingerprint",
            "snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        if len(str(value.get("head_sha") or "")) != 40:
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
