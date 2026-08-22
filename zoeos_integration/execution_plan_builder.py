from __future__ import annotations

import hashlib
import json


class ExecutionPlanBuilderError(ValueError):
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


class ExecutionPlanBuilder:
    """Build a deterministic, non-executing plan from a verified selected-candidate binding."""

    @staticmethod
    def verify_binding(binding):
        value = dict(binding or {})
        fp = str(value.get("selected_candidate_binding_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("selected_candidate_binding_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_selected_candidate_binding_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("binding_only") is not True:
            return False
        if value.get("ready_for_execution_planning") is not True:
            return False
        if value.get("blockers"):
            return False
        if value.get("required_next_action") != "prepare_execution_plan":
            return False
        if not value.get("files") or not value.get("tests") or not value.get("rollback"):
            return False
        if len(str(value.get("snapshot_fingerprint") or "")) != 64:
            return False
        if len(str(value.get("selected_candidate_fingerprint") or "")) != 64:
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

    def build(self, binding, *, component_version):
        if not self.verify_binding(binding):
            raise ExecutionPlanBuilderError("selected_candidate_binding_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise ExecutionPlanBuilderError("component_version_required")

        files = sorted({str(x).strip() for x in binding["files"] if str(x).strip()})
        tests = sorted({str(x).strip() for x in binding["tests"] if str(x).strip()})
        rules = sorted({str(x).strip() for x in binding.get("rules_applied", []) if str(x).strip()})

        steps = [
            {
                "step": 1,
                "action": "confirm_bound_snapshot",
                "evidence": binding["snapshot_fingerprint"],
                "mutates_project": False,
            },
            {
                "step": 2,
                "action": "prepare_declared_file_changes",
                "files": files,
                "mutates_project": False,
            },
            {
                "step": 3,
                "action": "run_declared_validation_after_external_execution",
                "tests": tests,
                "mutates_project": False,
            },
            {
                "step": 4,
                "action": "apply_declared_rollback_if_validation_fails",
                "rollback": binding["rollback"],
                "mutates_project": False,
            },
        ]

        plan = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_prepared_execution_plan",
            "source_binding_fingerprint": binding[
                "selected_candidate_binding_fingerprint"
            ],
            "selected_candidate_fingerprint": binding[
                "selected_candidate_fingerprint"
            ],
            "snapshot_fingerprint": binding["snapshot_fingerprint"],
            "repository_full_name": binding["repository_full_name"],
            "branch": binding["branch"],
            "head_sha": binding["head_sha"],
            "selected_candidate_id": binding["selected_candidate_id"],
            "files": files,
            "tests": tests,
            "rollback": binding["rollback"],
            "rules_applied": rules,
            "steps": steps,
            "planning_only": True,
            "requires_external_executor": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        plan["execution_plan_fingerprint"] = _fingerprint(plan)
        return plan

    @staticmethod
    def verify(plan):
        value = dict(plan or {})
        fp = str(value.get("execution_plan_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("execution_plan_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_prepared_execution_plan":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("planning_only") is not True:
            return False
        if value.get("requires_external_executor") is not True:
            return False
        if not value.get("files") or not value.get("tests") or not value.get("rollback"):
            return False

        steps = list(value.get("steps") or [])
        if [s.get("step") for s in steps] != [1, 2, 3, 4]:
            return False
        if any(s.get("mutates_project") is not False for s in steps):
            return False

        for key in (
            "source_binding_fingerprint",
            "selected_candidate_fingerprint",
            "snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        if len(str(value.get("head_sha") or "")) != 40:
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
