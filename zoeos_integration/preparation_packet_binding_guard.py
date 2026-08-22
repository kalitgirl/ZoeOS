from __future__ import annotations

import hashlib
import json


class PreparationPacketBindingGuardError(ValueError):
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


class PreparationPacketBindingGuard:
    """Bind learned next-step preparation to exact, clean observed project state."""

    REQUIRED_EVIDENCE = {
        "exact_project_snapshot",
        "explicit_changed_files",
        "explicit_smoke_or_integrity_tests",
        "explicit_rollback_instruction",
    }

    @classmethod
    def verify_packet(cls, packet):
        value = dict(packet or {})
        fp = str(value.get("preparation_packet_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("preparation_packet_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_next_safe_step_preparation_packet":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("preparation_only") is not True:
            return False
        if value.get("ready_for_candidate_generation") is not True:
            return False
        if not value.get("required_rules"):
            return False
        if len(str(value.get("source_learning_summary_fingerprint") or "")) != 64:
            return False
        if not cls.REQUIRED_EVIDENCE.issubset(
            set(value.get("required_evidence") or [])
        ):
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

    def bind(self, packet, snapshot, evidence, *, component_version):
        if not self.verify_packet(packet):
            raise PreparationPacketBindingGuardError(
                "preparation_packet_not_verified"
            )
        if not self.verify_snapshot(snapshot):
            raise PreparationPacketBindingGuardError(
                "project_snapshot_not_verified"
            )

        version = str(component_version or "").strip()
        if not version:
            raise PreparationPacketBindingGuardError(
                "component_version_required"
            )

        observed = dict(evidence or {})
        changed_files = sorted({
            str(x).strip()
            for x in observed.get("changed_files", [])
            if str(x).strip()
        })
        tests = sorted({
            str(x).strip()
            for x in observed.get("tests", [])
            if str(x).strip()
        })
        rollback = str(observed.get("rollback") or "").strip()

        blockers = []
        if not changed_files:
            blockers.append("explicit_changed_files_required")
        if not tests:
            blockers.append("explicit_smoke_or_integrity_tests_required")
        if not rollback:
            blockers.append("explicit_rollback_instruction_required")

        snapshot_paths = {
            str(row.get("path") or "")
            for row in snapshot.get("files", [])
        }
        if any(path not in snapshot_paths for path in changed_files):
            blockers.append("changed_files_not_present_in_bound_snapshot")

        if observed.get("requires_network") is True:
            blockers.append("network_dependency_forbidden")
        if observed.get("requires_untrusted_commands") is True:
            blockers.append("untrusted_commands_forbidden")
        if observed.get("destructive") is True:
            blockers.append("destructive_change_forbidden")
        if observed.get("requires_promotion") is True:
            blockers.append("promotion_required_forbidden")

        ready = not blockers
        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_candidate_generation_readiness",
            "preparation_packet_fingerprint": packet[
                "preparation_packet_fingerprint"
            ],
            "source_learning_summary_fingerprint": packet[
                "source_learning_summary_fingerprint"
            ],
            "snapshot_fingerprint": snapshot["snapshot_fingerprint"],
            "repository_full_name": snapshot["repository_full_name"],
            "branch": snapshot["branch"],
            "head_sha": snapshot["head_sha"],
            "changed_files": changed_files,
            "tests": tests,
            "rollback": rollback,
            "priority_blocker": packet.get("priority_blocker"),
            "required_rules": list(packet.get("required_rules") or []),
            "ready_for_candidate_generation": ready,
            "blockers": blockers,
            "required_next_action": (
                "generate_bounded_candidates"
                if ready
                else "repair_preparation_evidence"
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
        decision["candidate_generation_readiness_fingerprint"] = _fingerprint(
            decision
        )
        return decision

    @staticmethod
    def verify(decision):
        value = dict(decision or {})
        fp = str(
            value.get("candidate_generation_readiness_fingerprint") or ""
        )
        unsigned = dict(value)
        unsigned.pop("candidate_generation_readiness_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_candidate_generation_readiness":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("binding_only") is not True:
            return False

        ready = value.get("ready_for_candidate_generation") is True
        expected = (
            "generate_bounded_candidates"
            if ready
            else "repair_preparation_evidence"
        )
        if value.get("required_next_action") != expected:
            return False
        if ready and value.get("blockers"):
            return False
        if not ready and not value.get("blockers"):
            return False

        for key in (
            "preparation_packet_fingerprint",
            "source_learning_summary_fingerprint",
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
