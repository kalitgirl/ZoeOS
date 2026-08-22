from __future__ import annotations

import hashlib
import json


class StageResultCheckpointAdapterError(ValueError):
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


class StageResultCheckpointAdapter:
    """
    Verify the exact result produced by a stage-input contract and convert it into
    a checkpoint payload that can be recorded by CycleCheckpointLedger.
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

    RESULT_FINGERPRINT_FIELDS = {
        "zoeos_project_state_snapshot": "snapshot_fingerprint",
        "zoeos_candidate_generation_request": "candidate_generation_request_fingerprint",
        "zoeos_validated_candidate_set": "validated_candidate_set_fingerprint",
        "zoeos_selected_safe_candidate": "selected_safe_candidate_fingerprint",
        "zoeos_selected_candidate_binding_decision": "selected_candidate_binding_fingerprint",
        "zoeos_prepared_execution_plan": "execution_plan_fingerprint",
        "zoeos_execution_plan_preflight_decision": "execution_plan_preflight_fingerprint",
        "zoeos_external_executor_request": "external_executor_request_fingerprint",
        "zoeos_executor_outcome_learning": "learning_fingerprint",
    }

    @classmethod
    def verify_contract(cls, contract):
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
        if not str(value.get("stage_name") or "").strip():
            return False
        if value.get("expected_result_kind") not in cls.RESULT_FINGERPRINT_FIELDS:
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

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_result(cls, result, expected_kind):
        value = dict(result or {})
        if value.get("record_kind") != expected_kind:
            return False

        fp_field = cls.RESULT_FINGERPRINT_FIELDS.get(expected_kind)
        if fp_field is None:
            return False

        fp = str(value.get(fp_field) or "")
        unsigned = dict(value)
        unsigned.pop(fp_field, None)
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False

        # If the result carries authority fields, none may be elevated.
        for field in cls.AUTHORITY_FIELDS:
            if field in value and value.get(field) is not False:
                return False

        return True

    def adapt(self, contract, result, *, component_version, success=True):
        if not self.verify_contract(contract):
            raise StageResultCheckpointAdapterError("stage_input_contract_not_verified")

        expected_kind = contract["expected_result_kind"]
        if not self.verify_result(result, expected_kind):
            raise StageResultCheckpointAdapterError("stage_result_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise StageResultCheckpointAdapterError("component_version_required")

        success = success is True
        fp_field = self.RESULT_FINGERPRINT_FIELDS[expected_kind]
        result_fp = result[fp_field]

        checkpoint = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_cycle_stage_result_checkpoint",
            "source_stage_input_contract_fingerprint": contract[
                "stage_input_contract_fingerprint"
            ],
            "source_cycle_plan_fingerprint": contract[
                "source_cycle_plan_fingerprint"
            ],
            "source_cycle_ledger_fingerprint": contract[
                "source_cycle_ledger_fingerprint"
            ],
            "snapshot_fingerprint": contract["snapshot_fingerprint"],
            "stage_order": contract["stage_order"],
            "stage_name": contract["stage_name"],
            "result_kind": expected_kind,
            "result_fingerprint_field": fp_field,
            "result_fingerprint": result_fp,
            "success": success,
            "ledger_record": {
                "stage_order": contract["stage_order"],
                "stage_name": contract["stage_name"],
                "result_fingerprint": result_fp,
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
        checkpoint["stage_result_checkpoint_fingerprint"] = _fingerprint(checkpoint)
        return checkpoint

    @classmethod
    def verify(cls, checkpoint):
        value = dict(checkpoint or {})
        fp = str(value.get("stage_result_checkpoint_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_result_checkpoint_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_cycle_stage_result_checkpoint":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("checkpoint_adapter_only") is not True:
            return False
        if value.get("result_kind") not in cls.RESULT_FINGERPRINT_FIELDS:
            return False
        if value.get("result_fingerprint_field") != cls.RESULT_FINGERPRINT_FIELDS[
            value["result_kind"]
        ]:
            return False
        if len(str(value.get("result_fingerprint") or "")) != 64:
            return False
        if not isinstance(value.get("stage_order"), int) or value["stage_order"] < 1:
            return False
        if not str(value.get("stage_name") or "").strip():
            return False

        success = value.get("success") is True
        expected_action = (
            "record_checkpoint_and_continue_validation"
            if success
            else "record_checkpoint_and_stop_cycle"
        )
        if value.get("required_next_action") != expected_action:
            return False

        ledger_record = dict(value.get("ledger_record") or {})
        if ledger_record != {
            "stage_order": value["stage_order"],
            "stage_name": value["stage_name"],
            "result_fingerprint": value["result_fingerprint"],
            "success": success,
        }:
            return False

        for key in (
            "source_stage_input_contract_fingerprint",
            "source_cycle_plan_fingerprint",
            "source_cycle_ledger_fingerprint",
            "snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
