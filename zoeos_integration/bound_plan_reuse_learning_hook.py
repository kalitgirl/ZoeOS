from __future__ import annotations
import hashlib
import json


class BoundPlanReuseLearningHookError(ValueError):
    pass


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class BoundPlanReuseLearningHook:
    """Turn verified bound-plan reuse decisions into bounded reusable learning."""

    @staticmethod
    def verify_reuse_decision(decision):
        value = dict(decision or {})
        fp = str(value.get("bound_plan_reuse_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("bound_plan_reuse_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_bound_plan_reuse_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("orchestration_only") is not True:
            return False

        can_reuse = value.get("can_reuse_bound_plan") is True
        expected_action = (
            "reuse_bound_plan"
            if can_reuse
            else "invalidate_and_prepare_new_safe_step"
        )
        if value.get("required_next_action") != expected_action:
            return False
        if can_reuse and value.get("blockers"):
            return False
        if not can_reuse and not value.get("blockers"):
            return False

        for key in (
            "execution_authorized",
            "repository_mutation_authorized",
            "network_authorized",
            "project_command_authorized",
            "push_authorized",
            "merge_authorized",
            "release_authorized",
            "promotion_authorized",
        ):
            if value.get(key) is not False:
                return False

        return True

    @staticmethod
    def _lesson(blocker):
        mapping = {
            "branch_changed": "rebind prepared steps after branch changes",
            "head_sha_changed": "reinspect project state after HEAD changes before reusing a plan",
            "current_working_tree_not_clean": "require a clean working tree before reusing a bound plan",
            "project_files_changed": "rebuild the safe-step proposal after tracked project files change",
        }
        return mapping.get(
            blocker,
            f"resolve bound-plan reuse blocker before retrying: {blocker}",
        )

    def learn(self, decision, *, component_version):
        if not self.verify_reuse_decision(decision):
            raise BoundPlanReuseLearningHookError(
                "bound_plan_reuse_decision_not_verified"
            )

        version = str(component_version or "").strip()
        if not version:
            raise BoundPlanReuseLearningHookError("component_version_required")

        can_reuse = decision["can_reuse_bound_plan"] is True
        blockers = sorted({
            str(x).strip()
            for x in decision.get("blockers", [])
            if str(x).strip()
        })

        if can_reuse:
            outcome = "reused"
            success_delta = 1
            failure_delta = 0
            lessons = [
                "preserve exact snapshot binding before reusing a prepared safe step",
                "reuse a bound plan only when the verified project state remains unchanged and clean",
            ]
        else:
            outcome = "invalidated"
            success_delta = 0
            failure_delta = 1
            lessons = sorted({self._lesson(blocker) for blocker in blockers})

        record = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_bound_plan_reuse_learning_record",
            "source_bound_plan_reuse_fingerprint": decision[
                "bound_plan_reuse_fingerprint"
            ],
            "candidate_id": decision.get("candidate_id"),
            "outcome": outcome,
            "blocker_reasons": blockers,
            "success_delta": success_delta,
            "failure_delta": failure_delta,
            "reusable_lessons": lessons,
            "learning_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        record["bound_plan_reuse_learning_fingerprint"] = _fingerprint(record)
        return record

    @staticmethod
    def verify(record):
        value = dict(record or {})
        fp = str(value.get("bound_plan_reuse_learning_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("bound_plan_reuse_learning_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_bound_plan_reuse_learning_record":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("learning_only") is not True:
            return False
        if not value.get("reusable_lessons"):
            return False
        if (value.get("success_delta"), value.get("failure_delta")) not in (
            (1, 0),
            (0, 1),
        ):
            return False
        if value.get("outcome") == "reused" and value.get("blocker_reasons"):
            return False
        if value.get("outcome") == "invalidated" and not value.get("blocker_reasons"):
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
