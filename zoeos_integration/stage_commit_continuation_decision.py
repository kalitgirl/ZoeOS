from __future__ import annotations

import hashlib
import json


class StageCommitContinuationDecisionError(ValueError):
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


class StageCommitContinuationDecisionBuilder:
    """
    Convert a verified stage-checkpoint commit receipt plus the exact cycle plan
    into the next safe orchestration decision.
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

    @classmethod
    def verify_cycle_plan(cls, plan):
        value = dict(plan or {})
        fp = str(value.get("self_improvement_cycle_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("self_improvement_cycle_fingerprint", None)
        if value.get("schema_version") != 1 or value.get("record_kind") != "zoeos_self_improvement_cycle_plan":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp or value.get("planning_only") is not True:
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
        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_receipt(cls, receipt):
        value = dict(receipt or {})
        fp = str(value.get("stage_checkpoint_commit_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_checkpoint_commit_fingerprint", None)
        if value.get("schema_version") != 1 or value.get("record_kind") != "zoeos_stage_checkpoint_commit_receipt":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp or value.get("commit_only") is not True:
            return False
        for key in ("source_stage_checkpoint_fingerprint","previous_cycle_ledger_fingerprint","updated_cycle_ledger_fingerprint","source_cycle_plan_fingerprint","result_fingerprint"):
            if len(str(value.get(key) or "")) != 64:
                return False
        updated = dict(value.get("updated_ledger") or {})
        ledger_fp = str(updated.get("cycle_ledger_fingerprint") or "")
        unsigned_ledger = dict(updated)
        unsigned_ledger.pop("cycle_ledger_fingerprint", None)
        if updated.get("record_kind") != "zoeos_self_improvement_cycle_ledger":
            return False
        if len(ledger_fp) != 64 or _fingerprint(unsigned_ledger) != ledger_fp:
            return False
        if ledger_fp != value.get("updated_cycle_ledger_fingerprint"):
            return False
        if updated.get("source_cycle_fingerprint") != value.get("source_cycle_plan_fingerprint"):
            return False
        checkpoints = list(updated.get("checkpoints") or [])
        if not checkpoints or updated.get("completed_stage_count") != len(checkpoints):
            return False
        if updated.get("completed_stage_count") != value.get("completed_stage_count"):
            return False
        if updated.get("next_stage_order") != value.get("next_stage_order"):
            return False
        last = checkpoints[-1]
        if last != {"stage_order": value.get("stage_order"),"stage_name": value.get("stage_name"),"result_fingerprint": value.get("result_fingerprint"),"success": value.get("success") is True}:
            return False
        if (updated.get("cycle_stopped") is True) != (value.get("cycle_stopped") is True):
            return False
        if (updated.get("cycle_complete") is True) != (value.get("cycle_complete") is True):
            return False
        if value.get("cycle_stopped") is True and value.get("cycle_complete") is True:
            return False
        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    def decide(self, plan, receipt, *, component_version):
        if not self.verify_cycle_plan(plan):
            raise StageCommitContinuationDecisionError("cycle_plan_not_verified")
        if not self.verify_receipt(receipt):
            raise StageCommitContinuationDecisionError("commit_receipt_not_verified")
        version = str(component_version or "").strip()
        if not version:
            raise StageCommitContinuationDecisionError("component_version_required")
        if receipt["source_cycle_plan_fingerprint"] != plan["self_improvement_cycle_fingerprint"]:
            raise StageCommitContinuationDecisionError("receipt_plan_fingerprint_mismatch")
        if int(receipt["updated_ledger"]["stage_count"]) != int(plan["stage_count"]):
            raise StageCommitContinuationDecisionError("receipt_plan_stage_count_mismatch")
        stage_map = {int(stage["order"]): str(stage["stage"]) for stage in plan["stages"]}
        committed_order = int(receipt["stage_order"])
        if stage_map.get(committed_order) != receipt["stage_name"]:
            raise StageCommitContinuationDecisionError("committed_stage_name_mismatch")
        stopped = receipt.get("cycle_stopped") is True
        complete = receipt.get("cycle_complete") is True
        next_order = receipt.get("next_stage_order")
        if stopped:
            mode = "failure"; next_name = None; required_next_action = "reinspect_failed_stage_before_new_cycle"
        elif complete:
            mode = "complete"; next_name = None; required_next_action = "summarize_verified_cycle_outcome"
        else:
            if not isinstance(next_order, int):
                raise StageCommitContinuationDecisionError("next_stage_order_required")
            next_name = stage_map.get(next_order)
            if next_name is None:
                raise StageCommitContinuationDecisionError("next_stage_outside_cycle_plan")
            if next_order != committed_order + 1:
                raise StageCommitContinuationDecisionError("next_stage_sequence_invalid")
            mode = "continue"; required_next_action = "prepare_next_stage_dispatch"
        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_stage_commit_continuation_decision",
            "source_stage_checkpoint_commit_fingerprint": receipt["stage_checkpoint_commit_fingerprint"],
            "source_cycle_plan_fingerprint": plan["self_improvement_cycle_fingerprint"],
            "updated_cycle_ledger_fingerprint": receipt["updated_cycle_ledger_fingerprint"],
            "committed_stage_order": committed_order,
            "committed_stage_name": receipt["stage_name"],
            "completed_stage_count": receipt["completed_stage_count"],
            "continuation_mode": mode,
            "next_stage_order": next_order if mode == "continue" else None,
            "next_stage_name": next_name,
            "cycle_stopped": stopped,
            "cycle_complete": complete,
            "required_next_action": required_next_action,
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
        decision["stage_commit_continuation_fingerprint"] = _fingerprint(decision)
        return decision

    @classmethod
    def verify(cls, decision):
        value = dict(decision or {})
        fp = str(value.get("stage_commit_continuation_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_commit_continuation_fingerprint", None)
        if value.get("schema_version") != 1 or value.get("record_kind") != "zoeos_stage_commit_continuation_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp or value.get("orchestration_only") is not True:
            return False
        mode = value.get("continuation_mode")
        if mode not in ("continue", "failure", "complete"):
            return False
        if mode == "continue":
            if value.get("required_next_action") != "prepare_next_stage_dispatch" or not isinstance(value.get("next_stage_order"), int) or not str(value.get("next_stage_name") or "").strip() or value.get("cycle_stopped") or value.get("cycle_complete"):
                return False
        elif mode == "failure":
            if value.get("required_next_action") != "reinspect_failed_stage_before_new_cycle" or value.get("next_stage_order") is not None or value.get("next_stage_name") is not None or value.get("cycle_stopped") is not True:
                return False
        else:
            if value.get("required_next_action") != "summarize_verified_cycle_outcome" or value.get("next_stage_order") is not None or value.get("next_stage_name") is not None or value.get("cycle_complete") is not True:
                return False
        for key in ("source_stage_checkpoint_commit_fingerprint","source_cycle_plan_fingerprint","updated_cycle_ledger_fingerprint"):
            if len(str(value.get(key) or "")) != 64:
                return False
        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
