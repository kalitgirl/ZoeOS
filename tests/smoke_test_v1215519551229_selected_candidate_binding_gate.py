import copy
import hashlib
import json

from zoeos_integration.selected_candidate_binding_gate import (
    SelectedCandidateBindingGate,
    SelectedCandidateBindingGateError,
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


def snapshot(files=None, clean=True):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.19",
        "record_kind": "zoeos_project_state_snapshot",
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "working_tree_clean": clean,
        "file_count": len(files or ["a.py", "tests/smoke.py"]),
        "files": [
            {"path": p, "bytes": 100, "sha256": str(i + 1) * 64}
            for i, p in enumerate(files or ["a.py", "tests/smoke.py"])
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


def selection(snapshot_fp):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.28",
        "record_kind": "zoeos_selected_safe_candidate",
        "source_candidate_set_fingerprint": "1" * 64,
        "source_request_fingerprint": "2" * 64,
        "snapshot_fingerprint": snapshot_fp,
        "selected_candidate_id": "small",
        "selected_candidate_fingerprint": "3" * 64,
        "title": "Small safe change",
        "intent": "Add one bounded verifier.",
        "files": ["a.py"],
        "tests": ["python3 tests/smoke.py"],
        "rollback": "Remove additive files.",
        "rules_applied": ["preserve snapshot binding"],
        "selection_score": {
            "risk_score": 10,
            "file_count": 1,
            "test_count": 1,
            "description_size": 20,
        },
        "selection_reason": "lowest deterministic bounded-risk score",
        "selection_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["selected_safe_candidate_fingerprint"] = h(value)
    return value


gate = SelectedCandidateBindingGate()
checks = 0

snap = snapshot()
sel = selection(snap["snapshot_fingerprint"])

decision = gate.bind(
    sel,
    snap,
    component_version="1.21.5.5.19.55.12.29",
)
assert decision["ready_for_execution_planning"] is True
assert decision["required_next_action"] == "prepare_execution_plan"
checks += 1

assert gate.verify(decision)
checks += 1

mismatch_snap = snapshot(files=["b.py", "tests/smoke.py"])
try:
    gate.bind(
        sel,
        mismatch_snap,
        component_version="1.21.5.5.19.55.12.29",
    )
    raise AssertionError("snapshot mismatch accepted")
except SelectedCandidateBindingGateError:
    checks += 1

tampered_selection = copy.deepcopy(sel)
tampered_selection["selected_candidate_id"] = "changed"
try:
    gate.bind(
        tampered_selection,
        snap,
        component_version="1.21.5.5.19.55.12.29",
    )
    raise AssertionError("tampered selection accepted")
except SelectedCandidateBindingGateError:
    checks += 1

dirty = snapshot(clean=False)
try:
    gate.bind(
        selection(dirty["snapshot_fingerprint"]),
        dirty,
        component_version="1.21.5.5.19.55.12.29",
    )
    raise AssertionError("dirty snapshot accepted")
except SelectedCandidateBindingGateError:
    checks += 1

tampered_decision = copy.deepcopy(decision)
tampered_decision["head_sha"] = "b" * 40
assert not gate.verify(tampered_decision)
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
