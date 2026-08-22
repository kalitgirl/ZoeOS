from __future__ import annotations

import hashlib
import json


class CycleOutcomeSummaryBuilderError(ValueError):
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


class CycleOutcomeSummaryBuilder:
    """
    Summarize a verified completed self-improvement cycle into a reusable,
    fingerprint-bound outcome record for later learning and planning.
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

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_continuation_decision(cls, decision):
        value = dict(decision or {})
        fp = str(value.get("stage_commit_continuation_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_commit_continuation_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_stage_commit_continuation_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("orchestration_only") is not True:
            return False
        if value.get("continuation_mode") != "complete":
            return False
        if value.get("required_next_action") != "summarize_verified_cycle_outcome":
            return False
        if value.get("cycle_complete") is not True:
            return False
        if value.get("cycle_stopped") is True:
            return False
        if value.get("next_stage_order") is not None:
            return False
        if value.get("next_stage_name") is not None:
            return False

        for key in (
            "source_stage_checkpoint_commit_fingerprint",
            "source_cycle_plan_fingerprint",
            "updated_cycle_ledger_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_ledger(cls, ledger):
        value = dict(ledger or {})
        fp = str(value.get("cycle_ledger_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("cycle_ledger_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_self_improvement_cycle_ledger":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("ledger_only") is not True:
            return False
        if value.get("cycle_complete") is not True:
            return False
        if value.get("cycle_stopped") is True:
            return False

        checkpoints = list(value.get("checkpoints") or [])
        try:
            stage_count = int(value.get("stage_count"))
            completed = int(value.get("completed_stage_count"))
        except (TypeError, ValueError):
            return False

        if stage_count <= 0 or completed != stage_count or completed != len(checkpoints):
            return False
        if value.get("next_stage_order") is not None:
            return False
        if [row.get("stage_order") for row in checkpoints] != list(range(1, stage_count + 1)):
            return False
        if any(row.get("success") is not True for row in checkpoints):
            return False
        if any(len(str(row.get("result_fingerprint") or "")) != 64 for row in checkpoints):
            return False

        return all(value.get(field) is False for field in (
            "execution_authorized",
            "repository_mutation_authorized",
            "network_authorized",
            "push_authorized",
            "merge_authorized",
            "release_authorized",
            "promotion_authorized",
        ))

    def build(self, plan, continuation_decision, completed_ledger, *, component_version):
        if not self.verify_cycle_plan(plan):
            raise CycleOutcomeSummaryBuilderError("cycle_plan_not_verified")
        if not self.verify_continuation_decision(continuation_decision):
            raise CycleOutcomeSummaryBuilderError("completion_decision_not_verified")
        if not self.verify_ledger(completed_ledger):
            raise CycleOutcomeSummaryBuilderError("completed_ledger_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise CycleOutcomeSummaryBuilderError("component_version_required")

        plan_fp = plan["self_improvement_cycle_fingerprint"]
        if continuation_decision["source_cycle_plan_fingerprint"] != plan_fp:
            raise CycleOutcomeSummaryBuilderError("completion_decision_plan_mismatch")
        if completed_ledger["source_cycle_fingerprint"] != plan_fp:
            raise CycleOutcomeSummaryBuilderError("completed_ledger_plan_mismatch")
        if continuation_decision["updated_cycle_ledger_fingerprint"] != completed_ledger[
            "cycle_ledger_fingerprint"
        ]:
            raise CycleOutcomeSummaryBuilderError("completion_decision_ledger_mismatch")

        if int(plan["stage_count"]) != int(completed_ledger["stage_count"]):
            raise CycleOutcomeSummaryBuilderError("plan_ledger_stage_count_mismatch")

        stage_map = {
            int(stage["order"]): str(stage["stage"])
            for stage in plan["stages"]
        }

        stage_results = []
        for checkpoint in completed_ledger["checkpoints"]:
            order = int(checkpoint["stage_order"])
            expected_name = stage_map.get(order)
            if expected_name != checkpoint["stage_name"]:
                raise CycleOutcomeSummaryBuilderError("checkpoint_stage_name_mismatch")
            stage_results.append(
                {
                    "stage_order": order,
                    "stage_name": expected_name,
                    "result_fingerprint": checkpoint["result_fingerprint"],
                    "success": True,
                }
            )

        summary = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_verified_cycle_outcome_summary",
            "source_cycle_plan_fingerprint": plan_fp,
            "source_completion_decision_fingerprint": continuation_decision[
                "stage_commit_continuation_fingerprint"
            ],
            "source_completed_ledger_fingerprint": completed_ledger[
                "cycle_ledger_fingerprint"
            ],
            "stage_count": int(plan["stage_count"]),
            "completed_stage_count": int(completed_ledger["completed_stage_count"]),
            "all_stages_successful": True,
            "stage_results": stage_results,
            "learned_rules_carried_forward": sorted({
                str(rule).strip()
                for rule in plan.get("learned_rules", [])
                if str(rule).strip()
            }),
            "recommended_next_action": "feed_verified_cycle_outcome_into_learning",
            "summary_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        summary["verified_cycle_outcome_fingerprint"] = _fingerprint(summary)
        return summary

    @classmethod
    def verify(cls, summary):
        value = dict(summary or {})
        fp = str(value.get("verified_cycle_outcome_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("verified_cycle_outcome_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_verified_cycle_outcome_summary":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("summary_only") is not True:
            return False
        if value.get("all_stages_successful") is not True:
            return False
        if value.get("recommended_next_action") != (
            "feed_verified_cycle_outcome_into_learning"
        ):
            return False

        stage_count = value.get("stage_count")
        completed = value.get("completed_stage_count")
        results = list(value.get("stage_results") or [])
        if not isinstance(stage_count, int) or stage_count <= 0:
            return False
        if completed != stage_count or len(results) != stage_count:
            return False
        if [row.get("stage_order") for row in results] != list(
            range(1, stage_count + 1)
        ):
            return False
        if any(row.get("success") is not True for row in results):
            return False
        if any(len(str(row.get("result_fingerprint") or "")) != 64 for row in results):
            return False

        for key in (
            "source_cycle_plan_fingerprint",
            "source_completion_decision_fingerprint",
            "source_completed_ledger_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
