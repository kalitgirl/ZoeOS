from __future__ import annotations

import hashlib
import json


class SelfImprovementCyclePlannerError(ValueError):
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


class SelfImprovementCyclePlanner:
    """Prepare the next bounded ZoeOS self-improvement cycle from verified learning."""

    STAGES = (
        "inspect_project_state",
        "prepare_bounded_candidates",
        "validate_candidate_set",
        "select_lowest_risk_candidate",
        "bind_candidate_to_current_snapshot",
        "prepare_non_executing_plan",
        "preflight_plan_against_fresh_snapshot",
        "prepare_external_executor_request",
        "learn_from_verified_executor_outcome",
    )

    @staticmethod
    def verify_learning_summary(summary):
        value = dict(summary or {})
        fp = str(value.get("learning_summary_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("learning_summary_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_verified_evolution_learning_summary":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("learning_only") is not True:
            return False

        count = int(value.get("entry_count") or 0)
        successes = int(value.get("success_count") or 0)
        failures = int(value.get("failure_count") or 0)
        source_fps = list(value.get("source_entry_fingerprints") or [])

        if count <= 0 or successes + failures != count:
            return False
        if len(source_fps) != count or len(set(source_fps)) != count:
            return False
        if not value.get("reusable_rules"):
            return False

        return all(
            value.get(key) is False
            for key in (
                "execution_authorized",
                "code_modified",
                "repository_action_performed",
                "network_action_performed",
                "project_command_executed",
            )
        )

    def build(self, summary, *, component_version):
        if not self.verify_learning_summary(summary):
            raise SelfImprovementCyclePlannerError("learning_summary_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise SelfImprovementCyclePlannerError("component_version_required")

        rules = sorted(
            {
                str(rule).strip()
                for rule in summary.get("reusable_rules", [])
                if str(rule).strip()
            }
        )
        guidance = str(summary.get("next_step_guidance") or "").strip()

        stage_records = []
        for index, stage in enumerate(self.STAGES, start=1):
            stage_records.append(
                {
                    "order": index,
                    "stage": stage,
                    "requires_previous_stage_success": index > 1,
                    "stop_on_validation_failure": True,
                    "mutates_project": False,
                }
            )

        plan = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_self_improvement_cycle_plan",
            "source_learning_summary_fingerprint": summary[
                "learning_summary_fingerprint"
            ],
            "source_kind": summary.get("source_kind"),
            "observed_success_count": int(summary["success_count"]),
            "observed_failure_count": int(summary["failure_count"]),
            "learned_rules": rules,
            "next_step_guidance": guidance,
            "stages": stage_records,
            "stage_count": len(stage_records),
            "cycle_invariants": [
                "preserve_exact_source_fingerprints",
                "inspect_before_proposing",
                "prefer_one_bounded_reversible_change",
                "validate_before_selection",
                "rebind_after_project_drift",
                "run_only_declared_tests",
                "rollback_after_failed_validation",
                "learn_only_from_verified_outcomes",
            ],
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
        plan["self_improvement_cycle_fingerprint"] = _fingerprint(plan)
        return plan

    @staticmethod
    def verify(plan):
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
        if value.get("stage_count") != len(stages):
            return False
        if [stage.get("order") for stage in stages] != list(
            range(1, len(stages) + 1)
        ):
            return False
        if any(stage.get("mutates_project") is not False for stage in stages):
            return False
        if any(stage.get("stop_on_validation_failure") is not True for stage in stages):
            return False
        if value.get("required_next_action") != "inspect_project_state":
            return False
        if not value.get("learned_rules"):
            return False
        if len(str(value.get("source_learning_summary_fingerprint") or "")) != 64:
            return False

        return all(
            value.get(key) is False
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
