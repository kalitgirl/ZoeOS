from __future__ import annotations

import hashlib
import json


class ResumeStageDispatchPacketError(ValueError):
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


class ResumeStageDispatchPacketBuilder:
    """
    Convert a verified resume-evidence bundle into a deterministic, non-executing
    stage-dispatch packet for the exact next ZoeOS self-improvement stage.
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
    def verify_resume_bundle(cls, bundle):
        value = dict(bundle or {})
        fp = str(value.get("resume_evidence_bundle_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("resume_evidence_bundle_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_resume_evidence_bundle":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("evidence_only") is not True:
            return False
        if value.get("resume_ready") is not True:
            return False
        if value.get("required_next_action") != "resume_exact_verified_stage":
            return False

        completed = value.get("completed_stage_count")
        next_order = value.get("next_stage_order")
        if not isinstance(completed, int) or completed < 0:
            return False
        if not isinstance(next_order, int) or next_order < 1:
            return False
        if next_order != completed + 1:
            return False
        if not str(value.get("next_stage_name") or "").strip():
            return False

        for key in (
            "source_plan_bound_resume_fingerprint",
            "source_freshness_decision_fingerprint",
            "source_cycle_plan_fingerprint",
            "source_cycle_ledger_fingerprint",
            "current_snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        if len(str(value.get("head_sha") or "")) != 40:
            return False
        if not str(value.get("repository_full_name") or "").strip():
            return False
        if not str(value.get("branch") or "").strip():
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)

    def build(self, bundle, *, component_version):
        if not self.verify_resume_bundle(bundle):
            raise ResumeStageDispatchPacketError("resume_evidence_bundle_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise ResumeStageDispatchPacketError("component_version_required")

        stage_name = str(bundle["next_stage_name"]).strip()
        stage_order = int(bundle["next_stage_order"])

        dispatch = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_resume_stage_dispatch_packet",
            "source_resume_evidence_bundle_fingerprint": bundle[
                "resume_evidence_bundle_fingerprint"
            ],
            "source_cycle_plan_fingerprint": bundle[
                "source_cycle_plan_fingerprint"
            ],
            "source_cycle_ledger_fingerprint": bundle[
                "source_cycle_ledger_fingerprint"
            ],
            "snapshot_fingerprint": bundle["current_snapshot_fingerprint"],
            "repository_full_name": bundle["repository_full_name"],
            "branch": bundle["branch"],
            "head_sha": bundle["head_sha"],
            "completed_stage_count": int(bundle["completed_stage_count"]),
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
        dispatch["resume_stage_dispatch_fingerprint"] = _fingerprint(dispatch)
        return dispatch

    @classmethod
    def verify(cls, dispatch):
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
        if not isinstance(value.get("stage_order"), int) or value["stage_order"] < 1:
            return False
        if not str(value.get("stage_name") or "").strip():
            return False
        if not isinstance(value.get("completed_stage_count"), int):
            return False
        if value["completed_stage_count"] < 0:
            return False
        if value["completed_stage_count"] + 1 != value["stage_order"]:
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

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
