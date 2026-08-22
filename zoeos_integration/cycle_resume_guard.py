from __future__ import annotations

import hashlib
import json


class CycleResumeGuardError(ValueError):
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


class CycleResumeGuard:
    """Safely resume a checkpointed self-improvement cycle from verified state."""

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
        if any(value.get(field) is not False for field in cls.AUTHORITY_FIELDS):
            return False

        try:
            stage_count = int(value.get("stage_count"))
            completed = int(value.get("completed_stage_count"))
        except (TypeError, ValueError):
            return False

        if stage_count <= 0 or completed < 0 or completed > stage_count:
            return False

        checkpoints = list(value.get("checkpoints") or [])
        if completed != len(checkpoints):
            return False
        if [row.get("stage_order") for row in checkpoints] != list(
            range(1, completed + 1)
        ):
            return False

        failed_indexes = []
        for index, row in enumerate(checkpoints):
            if not str(row.get("stage_name") or "").strip():
                return False
            if len(str(row.get("result_fingerprint") or "")) != 64:
                return False
            if row.get("success") not in (True, False):
                return False
            if row.get("success") is False:
                failed_indexes.append(index)

        # A cycle ledger must stop at its first failure.
        if len(failed_indexes) > 1:
            return False
        if failed_indexes and failed_indexes[0] != len(checkpoints) - 1:
            return False

        stopped = value.get("cycle_stopped") is True
        complete = value.get("cycle_complete") is True
        next_stage = value.get("next_stage_order")

        if stopped and complete:
            return False

        if stopped:
            if not checkpoints or checkpoints[-1].get("success") is not False:
                return False
            if next_stage is not None:
                return False
            if completed >= stage_count:
                return False
        elif complete:
            if completed != stage_count:
                return False
            if any(row.get("success") is not True for row in checkpoints):
                return False
            if next_stage is not None:
                return False
        else:
            if any(row.get("success") is not True for row in checkpoints):
                return False
            if completed >= stage_count:
                return False
            if next_stage != completed + 1:
                return False

        return True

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
        if any(value.get(field) is not False for field in cls.AUTHORITY_FIELDS):
            return False

        seen = set()
        previous = None
        for row in value.get("files") or []:
            path = str(row.get("path") or "").strip()
            sha = str(row.get("sha256") or "").strip()
            size = row.get("bytes")
            if not path or path in seen:
                return False
            if previous is not None and path < previous:
                return False
            if len(sha) != 64:
                return False
            if not isinstance(size, int) or size < 0:
                return False
            seen.add(path)
            previous = path

        return True

    def evaluate(self, ledger, current_snapshot, *, component_version):
        if not self.verify_ledger(ledger):
            raise CycleResumeGuardError("ledger_not_verified")
        if not self.verify_snapshot(current_snapshot):
            raise CycleResumeGuardError("snapshot_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise CycleResumeGuardError("component_version_required")

        stopped = ledger.get("cycle_stopped") is True
        complete = ledger.get("cycle_complete") is True
        blockers = []
        if stopped:
            blockers.append("cycle_already_stopped")
        if complete:
            blockers.append("cycle_already_complete")

        resume_allowed = not blockers
        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_cycle_resume_decision",
            "source_cycle_ledger_fingerprint": ledger["cycle_ledger_fingerprint"],
            "current_snapshot_fingerprint": current_snapshot["snapshot_fingerprint"],
            "repository_full_name": current_snapshot["repository_full_name"],
            "branch": current_snapshot["branch"],
            "head_sha": current_snapshot["head_sha"],
            "completed_stage_count": ledger["completed_stage_count"],
            "next_stage_order": ledger.get("next_stage_order"),
            "resume_allowed": resume_allowed,
            "blockers": blockers,
            "required_next_action": (
                "resume_at_checkpointed_stage"
                if resume_allowed
                else "start_fresh_cycle_inspection"
            ),
            "resume_guard_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        decision["cycle_resume_decision_fingerprint"] = _fingerprint(decision)
        return decision

    @classmethod
    def verify(cls, decision):
        value = dict(decision or {})
        fp = str(value.get("cycle_resume_decision_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("cycle_resume_decision_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_cycle_resume_decision":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("resume_guard_only") is not True:
            return False
        if len(str(value.get("source_cycle_ledger_fingerprint") or "")) != 64:
            return False
        if len(str(value.get("current_snapshot_fingerprint") or "")) != 64:
            return False
        if len(str(value.get("head_sha") or "")) != 40:
            return False

        allowed = value.get("resume_allowed") is True
        expected_action = (
            "resume_at_checkpointed_stage"
            if allowed
            else "start_fresh_cycle_inspection"
        )
        if value.get("required_next_action") != expected_action:
            return False
        if allowed and value.get("blockers"):
            return False
        if not allowed and not value.get("blockers"):
            return False

        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
