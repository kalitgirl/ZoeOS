from __future__ import annotations

import hashlib
import json


class InspectionCheckpointFreshnessGuardError(ValueError):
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


class InspectionCheckpointFreshnessGuard:
    """
    Prevent a resumed self-improvement cycle from carrying a stale inspection
    checkpoint into later stages after the project snapshot has changed.
    """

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
        if len(str(value.get("head_sha") or "")) != 40:
            return False
        if not str(value.get("repository_full_name") or "").strip():
            return False
        if not str(value.get("branch") or "").strip():
            return False
        if value.get("file_count") != len(value.get("files") or []):
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    def evaluate(self, plan, ledger, current_snapshot, *, component_version):
        if not self.verify_cycle_plan(plan):
            raise InspectionCheckpointFreshnessGuardError("cycle_plan_not_verified")
        if not self.verify_ledger(ledger):
            raise InspectionCheckpointFreshnessGuardError("cycle_ledger_not_verified")
        if not self.verify_snapshot(current_snapshot):
            raise InspectionCheckpointFreshnessGuardError("snapshot_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise InspectionCheckpointFreshnessGuardError("component_version_required")

        if ledger["source_cycle_fingerprint"] != plan["self_improvement_cycle_fingerprint"]:
            raise InspectionCheckpointFreshnessGuardError("ledger_plan_fingerprint_mismatch")

        stages = {int(stage["order"]): str(stage["stage"]) for stage in plan["stages"]}
        checkpoints = list(ledger.get("checkpoints") or [])

        inspection_orders = [
            order for order, name in stages.items() if name == "inspect_project_state"
        ]
        if inspection_orders != [1]:
            raise InspectionCheckpointFreshnessGuardError(
                "inspect_project_state_must_be_unique_stage_one"
            )

        blockers = []
        inspection_checkpoint = None
        if checkpoints:
            first = checkpoints[0]
            if first.get("stage_name") != "inspect_project_state":
                blockers.append("stage_one_checkpoint_is_not_project_inspection")
            else:
                inspection_checkpoint = first

        if inspection_checkpoint is not None:
            if inspection_checkpoint.get("success") is not True:
                blockers.append("project_inspection_checkpoint_not_successful")
            elif inspection_checkpoint.get("result_fingerprint") != current_snapshot["snapshot_fingerprint"]:
                blockers.append("project_state_changed_since_inspection")

        next_stage = ledger.get("next_stage_order")
        if int(ledger.get("completed_stage_count") or 0) >= 1 and next_stage is not None and int(next_stage) > 1:
            if inspection_checkpoint is None:
                blockers.append("inspection_checkpoint_required_before_later_stage")

        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_inspection_checkpoint_freshness_decision",
            "source_cycle_plan_fingerprint": plan["self_improvement_cycle_fingerprint"],
            "source_cycle_ledger_fingerprint": ledger["cycle_ledger_fingerprint"],
            "current_snapshot_fingerprint": current_snapshot["snapshot_fingerprint"],
            "repository_full_name": current_snapshot["repository_full_name"],
            "branch": current_snapshot["branch"],
            "head_sha": current_snapshot["head_sha"],
            "inspection_checkpoint_fingerprint": (
                inspection_checkpoint.get("result_fingerprint")
                if inspection_checkpoint is not None
                else None
            ),
            "completed_stage_count": ledger["completed_stage_count"],
            "next_stage_order": next_stage,
            "fresh_for_resume": not blockers,
            "blockers": blockers,
            "required_next_action": (
                "continue_from_checkpointed_stage"
                if not blockers
                else "restart_cycle_with_fresh_project_inspection"
            ),
            "freshness_guard_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        decision["inspection_checkpoint_freshness_fingerprint"] = _fingerprint(
            decision
        )
        return decision

    @classmethod
    def verify(cls, decision):
        value = dict(decision or {})
        fp = str(value.get("inspection_checkpoint_freshness_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("inspection_checkpoint_freshness_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_inspection_checkpoint_freshness_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("freshness_guard_only") is not True:
            return False

        fresh = value.get("fresh_for_resume") is True
        expected = (
            "continue_from_checkpointed_stage"
            if fresh
            else "restart_cycle_with_fresh_project_inspection"
        )
        if value.get("required_next_action") != expected:
            return False
        if fresh and value.get("blockers"):
            return False
        if not fresh and not value.get("blockers"):
            return False

        for key in (
            "source_cycle_plan_fingerprint",
            "source_cycle_ledger_fingerprint",
            "current_snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        if len(str(value.get("head_sha") or "")) != 40:
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
