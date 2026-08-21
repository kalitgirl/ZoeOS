from __future__ import annotations

import hashlib
import json


class SelectedCandidateBindingGateError(ValueError):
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


class SelectedCandidateBindingGate:
    """Bind one selected safe candidate to exact current project state before later execution planning."""

    @staticmethod
    def verify_selected_candidate(selection):
        value = dict(selection or {})
        fp = str(value.get("selected_safe_candidate_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("selected_safe_candidate_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_selected_safe_candidate":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("selection_only") is not True:
            return False
        if not value.get("selected_candidate_id"):
            return False
        if len(str(value.get("selected_candidate_fingerprint") or "")) != 64:
            return False
        if not value.get("files") or not value.get("tests") or not value.get("rollback"):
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

    @staticmethod
    def verify_snapshot(snapshot):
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
        if value.get("file_count") != len(value.get("files") or []):
            return False
        if len(str(value.get("head_sha") or "")) != 40:
            return False
        if not str(value.get("repository_full_name") or "").strip():
            return False
        if not str(value.get("branch") or "").strip():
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

    def bind(self, selection, snapshot, *, component_version):
        if not self.verify_selected_candidate(selection):
            raise SelectedCandidateBindingGateError("selected_candidate_not_verified")
        if not self.verify_snapshot(snapshot):
            raise SelectedCandidateBindingGateError("project_snapshot_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise SelectedCandidateBindingGateError("component_version_required")

        if selection.get("snapshot_fingerprint") != snapshot.get("snapshot_fingerprint"):
            raise SelectedCandidateBindingGateError("selection_snapshot_mismatch")

        selected_files = sorted({
            str(x).strip()
            for x in selection.get("files", [])
            if str(x).strip()
        })
        snapshot_files = {
            str(row.get("path") or "").strip()
            for row in snapshot.get("files", [])
        }

        blockers = []
        missing = sorted(path for path in selected_files if path not in snapshot_files)
        if missing:
            blockers.append("selected_files_missing_from_current_snapshot")

        if snapshot.get("working_tree_clean") is not True:
            blockers.append("current_working_tree_not_clean")

        ready = not blockers

        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_selected_candidate_binding_decision",
            "selected_safe_candidate_fingerprint": selection[
                "selected_safe_candidate_fingerprint"
            ],
            "selected_candidate_fingerprint": selection[
                "selected_candidate_fingerprint"
            ],
            "snapshot_fingerprint": snapshot["snapshot_fingerprint"],
            "repository_full_name": snapshot["repository_full_name"],
            "branch": snapshot["branch"],
            "head_sha": snapshot["head_sha"],
            "selected_candidate_id": selection["selected_candidate_id"],
            "files": selected_files,
            "tests": sorted({
                str(x).strip()
                for x in selection.get("tests", [])
                if str(x).strip()
            }),
            "rollback": str(selection.get("rollback") or "").strip(),
            "rules_applied": sorted({
                str(x).strip()
                for x in selection.get("rules_applied", [])
                if str(x).strip()
            }),
            "ready_for_execution_planning": ready,
            "blockers": blockers,
            "required_next_action": (
                "prepare_execution_plan"
                if ready
                else "reinspect_and_reselect_candidate"
            ),
            "binding_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        decision["selected_candidate_binding_fingerprint"] = _fingerprint(decision)
        return decision

    @staticmethod
    def verify(decision):
        value = dict(decision or {})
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

        ready = value.get("ready_for_execution_planning") is True
        expected_action = (
            "prepare_execution_plan"
            if ready
            else "reinspect_and_reselect_candidate"
        )
        if value.get("required_next_action") != expected_action:
            return False
        if ready and value.get("blockers"):
            return False
        if not ready and not value.get("blockers"):
            return False

        for key in (
            "selected_safe_candidate_fingerprint",
            "selected_candidate_fingerprint",
            "snapshot_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        if len(str(value.get("head_sha") or "")) != 40:
            return False
        if not value.get("files") or not value.get("tests") or not value.get("rollback"):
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
