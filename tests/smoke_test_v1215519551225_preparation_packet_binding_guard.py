import copy
import hashlib
import json

from zoeos_integration.preparation_packet_binding_guard import (
    PreparationPacketBindingGuard,
    PreparationPacketBindingGuardError,
)


def h(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()


def packet():
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.24",
        "record_kind": "zoeos_next_safe_step_preparation_packet",
        "source_learning_summary_fingerprint": "1" * 64,
        "priority_blocker": "head_sha_changed",
        "required_rules": ["preserve snapshot binding"],
        "required_evidence": [
            "exact_project_snapshot",
            "explicit_changed_files",
            "explicit_smoke_or_integrity_tests",
            "explicit_rollback_instruction",
        ],
        "preparation_guidance": "Prepare one bounded reversible step.",
        "ready_for_candidate_generation": True,
        "preparation_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["preparation_packet_fingerprint"] = h(value)
    return value


def snapshot(clean=True):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.19",
        "record_kind": "zoeos_project_state_snapshot",
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "working_tree_clean": clean,
        "file_count": 2,
        "files": [
            {
                "path": "zoeos_integration/example.py",
                "bytes": 100,
                "sha256": "2" * 64,
            },
            {
                "path": "tests/smoke_example.py",
                "bytes": 80,
                "sha256": "3" * 64,
            },
        ],
        "inspection_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["snapshot_fingerprint"] = h(value)
    return value


guard = PreparationPacketBindingGuard()
checks = 0

decision = guard.bind(
    packet(),
    snapshot(),
    {
        "changed_files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke_example.py"],
        "rollback": "Remove the additive file.",
    },
    component_version="1.21.5.5.19.55.12.25",
)
assert decision["ready_for_candidate_generation"] is True
assert decision["required_next_action"] == "generate_bounded_candidates"
checks += 1

assert guard.verify(decision)
checks += 1

blocked = guard.bind(
    packet(),
    snapshot(),
    {"changed_files": [], "tests": [], "rollback": ""},
    component_version="1.21.5.5.19.55.12.25",
)
assert blocked["ready_for_candidate_generation"] is False
assert "explicit_changed_files_required" in blocked["blockers"]
assert "explicit_smoke_or_integrity_tests_required" in blocked["blockers"]
assert "explicit_rollback_instruction_required" in blocked["blockers"]
checks += 1

unknown = guard.bind(
    packet(),
    snapshot(),
    {
        "changed_files": ["not/in/snapshot.py"],
        "tests": ["python3 tests/smoke.py"],
        "rollback": "Delete file.",
    },
    component_version="1.21.5.5.19.55.12.25",
)
assert "changed_files_not_present_in_bound_snapshot" in unknown["blockers"]
checks += 1

unsafe = guard.bind(
    packet(),
    snapshot(),
    {
        "changed_files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke.py"],
        "rollback": "Delete file.",
        "requires_network": True,
        "requires_untrusted_commands": True,
        "destructive": True,
        "requires_promotion": True,
    },
    component_version="1.21.5.5.19.55.12.25",
)
assert unsafe["ready_for_candidate_generation"] is False
assert "network_dependency_forbidden" in unsafe["blockers"]
assert "untrusted_commands_forbidden" in unsafe["blockers"]
assert "destructive_change_forbidden" in unsafe["blockers"]
assert "promotion_required_forbidden" in unsafe["blockers"]
checks += 1

tampered_packet = packet()
tampered_packet["priority_blocker"] = "changed"
try:
    guard.bind(
        tampered_packet,
        snapshot(),
        {
            "changed_files": ["zoeos_integration/example.py"],
            "tests": ["python3 tests/smoke.py"],
            "rollback": "Delete file.",
        },
        component_version="x",
    )
    raise AssertionError("tampered packet accepted")
except PreparationPacketBindingGuardError:
    checks += 1

dirty = snapshot(clean=False)
dirty["snapshot_fingerprint"] = h({
    k: v for k, v in dirty.items() if k != "snapshot_fingerprint"
})
try:
    guard.bind(
        packet(),
        dirty,
        {
            "changed_files": ["zoeos_integration/example.py"],
            "tests": ["python3 tests/smoke.py"],
            "rollback": "Delete file.",
        },
        component_version="x",
    )
    raise AssertionError("dirty snapshot accepted")
except PreparationPacketBindingGuardError:
    checks += 1

tampered_decision = copy.deepcopy(decision)
tampered_decision["ready_for_candidate_generation"] = False
assert not guard.verify(tampered_decision)
checks += 1

assert all(
    decision[key] is False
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
checks += 1

print(f"PASS: {checks} checks")
