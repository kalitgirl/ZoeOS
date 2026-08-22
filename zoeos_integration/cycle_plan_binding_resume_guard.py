from __future__ import annotations

import hashlib
import json


class CyclePlanBindingResumeGuardError(ValueError):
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


class CyclePlanBindingResumeGuard:
    """Bind a resume decision to the exact verified self-improvement cycle plan."""

    AUTHORITY_FIELDS = (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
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
        if any(stage.get("stop_on_validation_failure") is not True for stage in stages):
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_cycle_ledger(cls, ledger):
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
        if len(str(value.get("source_cycle_fingerprint") or "")) != 64:
            return False

        checkpoints = list(value.get("checkpoints") or [])
        try:
            stage_count = int(value.get("stage_count"))
            completed = int(value.get("completed_stage_count"))
        except (TypeError, ValueError):
            return False

        if stage_count <= 0 or completed != len(checkpoints) or completed > stage_count:
            return False
        if [row.get("stage_order") for row in checkpoints] != list(range(1, completed + 1)):
            return False
        if any(len(str(row.get("result_fingerprint") or "")) != 64 for row in checkpoints):
            return False

        failed = [i for i, row in enumerate(checkpoints) if row.get("success") is False]
        if len(failed) > 1 or (failed and failed[0] != len(checkpoints) - 1):
            return False

        stopped = value.get("cycle_stopped") is True
        complete = value.get("cycle_complete") is True
        next_stage = value.get("next_stage_order")

        if stopped and complete:
            return False
        if stopped:
            if not checkpoints or checkpoints[-1].get("success") is not False or next_stage is not None:
                return False
        elif complete:
            if completed != stage_count or next_stage is not None:
                return False
            if any(row.get("success") is not True for row in checkpoints):
                return False
        else:
            if completed >= stage_count:
                return False
            if any(row.get("success") is not True for row in checkpoints):
                return False
            if next_stage != completed + 1:
                return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    @classmethod
    def verify_snapshot(cls, snapshot):
        value = dict(snapshot or {})
        fp = str(value.get("snapshot_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("snapshot_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_project_state_snapshot":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("inspection_only") is not True:
            return False
        if value.get("working_tree_clean") is not True:
            return False
        if not str(value.get("repository_full_name") or "").strip():
            return False
        if not str(value.get("branch") or "").strip():
            return False
        if len(str(value.get("head_sha") or "")) != 40:
            return False
        if value.get("file_count") != len(value.get("files") or []):
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    def evaluate(self, plan, ledger, snapshot, *, component_version):
        if not self.verify_cycle_plan(plan):
            raise CyclePlanBindingResumeGuardError("cycle_plan_not_verified")
        if not self.verify_cycle_ledger(ledger):
            raise CyclePlanBindingResumeGuardError("cycle_ledger_not_verified")
        if not self.verify_snapshot(snapshot):
            raise CyclePlanBindingResumeGuardError("snapshot_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise CyclePlanBindingResumeGuardError("component_version_required")

        if ledger["source_cycle_fingerprint"] != plan["self_improvement_cycle_fingerprint"]:
            raise CyclePlanBindingResumeGuardError("ledger_plan_fingerprint_mismatch")
        if int(ledger["stage_count"]) != int(plan["stage_count"]):
            raise CyclePlanBindingResumeGuardError("ledger_plan_stage_count_mismatch")

        stage_map = {int(stage["order"]): str(stage["stage"]) for stage in plan["stages"]}
        for checkpoint in ledger.get("checkpoints") or []:
            order = int(checkpoint["stage_order"])
            if checkpoint.get("stage_name") != stage_map.get(order):
                raise CyclePlanBindingResumeGuardError("checkpoint_stage_name_mismatch")

        stopped = ledger.get("cycle_stopped") is True
        complete = ledger.get("cycle_complete") is True
        blockers = []
        if stopped:
            blockers.append("cycle_already_stopped")
        if complete:
            blockers.append("cycle_already_complete")

        next_stage_order = ledger.get("next_stage_order")
        next_stage_name = stage_map.get(int(next_stage_order)) if next_stage_order is not None else None

        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_cycle_plan_bound_resume_decision",
            "source_cycle_plan_fingerprint": plan["self_improvement_cycle_fingerprint"],
            "source_cycle_ledger_fingerprint": ledger["cycle_ledger_fingerprint"],
            "current_snapshot_fingerprint": snapshot["snapshot_fingerprint"],
            "repository_full_name": snapshot["repository_full_name"],
            "branch": snapshot["branch"],
            "head_sha": snapshot["head_sha"],
            "completed_stage_count": ledger["completed_stage_count"],
            "next_stage_order": next_stage_order,
            "next_stage_name": next_stage_name,
            "resume_allowed": not blockers,
            "blockers": blockers,
            "required_next_action": (
                "resume_at_plan_bound_stage"
                if not blockers
                else "start_fresh_cycle_inspection"
            ),
            "binding_guard_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        decision["cycle_plan_bound_resume_fingerprint"] = _fingerprint(decision)
        return decision

    @classmethod
    def verify(cls, decision):
        value = dict(decision or {})
        fp = str(value.get("cycle_plan_bound_resume_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("cycle_plan_bound_resume_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_cycle_plan_bound_resume_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("binding_guard_only") is not True:
            return False
        if any(len(str(value.get(k) or "")) != 64 for k in (
            "source_cycle_plan_fingerprint",
            "source_cycle_ledger_fingerprint",
            "current_snapshot_fingerprint",
        )):
            return False
        if len(str(value.get("head_sha") or "")) != 40:
            return False

        allowed = value.get("resume_allowed") is True
        expected = "resume_at_plan_bound_stage" if allowed else "start_fresh_cycle_inspection"
        if value.get("required_next_action") != expected:
            return False
        if allowed and value.get("blockers"):
            return False
        if not allowed and not value.get("blockers"):
            return False
        if allowed and not value.get("next_stage_name"):
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
