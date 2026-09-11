import json
import tempfile
from pathlib import Path

from zoeos_integration.next_step_capabilities import (
    COMPLETION_EVIDENCE_POLICY_FILE,
    evaluate_completion_evidence,
    inspect_capability_backlog,
)

ROOT = Path(__file__).resolve().parents[1]


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def base_candidate(proposal_id, markers, checks=None, score=70):
    payload = {
        "proposal_id": proposal_id,
        "title": proposal_id.replace("_", " ").title(),
        "reason": "bounded semantic completion test",
        "risk": "low",
        "success_condition": "completion evidence remains deterministic",
        "required_inputs": [],
        "completion_markers": markers,
        "score": score,
        "executable": False,
    }
    if checks is not None:
        payload["completion_checks"] = checks
    return payload


def make_fixture(candidate):
    root = Path(tempfile.mkdtemp())
    write_json(root / "NEXT_STEP_POLICY.json", {
        "version": "fixture",
        "mode": "advisory_only",
        "capability_backlog_required": True,
    })
    policy = json.loads((ROOT / COMPLETION_EVIDENCE_POLICY_FILE).read_text(encoding="utf-8"))
    write_json(root / COMPLETION_EVIDENCE_POLICY_FILE, policy)
    write_json(root / "NEXT_STEP_CAPABILITY_BACKLOG.json", {
        "schema": "zoeos.next-step-capability-backlog.v1",
        "version": "fixture",
        "mode": "advisory_only",
        "candidates": [candidate],
    })
    return root


# Current ZoeOS must continue to prove the v0.30.13 capability complete
# semantically. The capability that was pending when v0.30.13 shipped may
# legitimately become complete in a later verified release, so this historical
# test tracks its presence without pinning mutable current completion state.
current_a = inspect_capability_backlog(ROOT)
current_b = inspect_capability_backlog(ROOT)
assert current_a == current_b
assert current_a["status"] == "verified"
completed = {item["proposal_id"]: item for item in current_a["completed"]}
pending_ids = {item["proposal_id"] for item in current_a["pending"]}
assert "verify_capability_completion_evidence" in completed
assert "materialize_fresh_next_step_proposal" in (set(completed) | pending_ids)
current_evidence = completed["verify_capability_completion_evidence"]["completion_evidence"]
assert current_evidence["complete"] is True
assert current_evidence["status"] == "verified_complete"
assert len(current_evidence["fingerprint_sha256"]) == 64

# Presence alone is no longer enough when semantic checks are declared.
candidate = base_candidate(
    "semantic_gate",
    ["marker.json", "module.py"],
    [
        {
            "kind": "json_version_at_least",
            "path": "marker.json",
            "field": "version",
            "minimum": "2.0.0",
        },
        {
            "kind": "python_defines",
            "path": "module.py",
            "symbols": ["expected_symbol"],
        },
    ],
)
fixture = make_fixture(candidate)
write_json(fixture / "marker.json", {"schema": "fixture", "version": "1.0.0"})
(fixture / "module.py").write_text(
    'raise RuntimeError("must never execute")\n\n'
    "def expected_symbol():\n"
    "    return True\n",
    encoding="utf-8",
)
before = inspect_capability_backlog(fixture)
assert before["status"] == "verified"
assert [item["proposal_id"] for item in before["pending"]] == ["semantic_gate"]
reasons = [
    item["reason"]
    for item in before["pending"][0]["completion_evidence"]["material"]["check_results"]
]
assert "json_version_too_old:version" in reasons

write_json(fixture / "marker.json", {"schema": "fixture", "version": "2.0.0"})
after = inspect_capability_backlog(fixture)
assert after["status"] == "verified"
assert [item["proposal_id"] for item in after["completed"]] == ["semantic_gate"]
assert after["completed"][0]["completion_evidence"]["complete"] is True

# The public evaluator is deterministic and never gains repository mutation authority.
evidence_a = evaluate_completion_evidence(
    fixture,
    proposal_id="semantic_gate",
    completion_markers=["marker.json", "module.py"],
    completion_checks=candidate["completion_checks"],
)
evidence_b = evaluate_completion_evidence(
    fixture,
    proposal_id="semantic_gate",
    completion_markers=["marker.json", "module.py"],
    completion_checks=list(reversed(candidate["completion_checks"])),
)
assert evidence_a == evidence_b
assert evidence_a["complete"] is True
assert evidence_a["authority"] == {
    "mode": "advisory_inspection_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}

# Unknown check kinds fail the backlog closed rather than silently becoming complete.
bad_kind = make_fixture(base_candidate(
    "bad_kind",
    ["marker.json"],
    [{"kind": "shell_command", "path": "marker.json"}],
))
write_json(bad_kind / "marker.json", {"version": "9.0.0"})
bad_kind_state = inspect_capability_backlog(bad_kind)
assert bad_kind_state["status"] == "invalid"
assert "completion_check_kind_not_allowed" in bad_kind_state["error"]

# A check cannot smuggle in an undeclared marker path.
undeclared = make_fixture(base_candidate(
    "undeclared_path",
    ["marker.json"],
    [{"kind": "nonempty", "path": "other.json"}],
))
write_json(undeclared / "marker.json", {"version": "9.0.0"})
write_json(undeclared / "other.json", {"version": "9.0.0"})
undeclared_state = inspect_capability_backlog(undeclared)
assert undeclared_state["status"] == "invalid"
assert "completion_check_path_not_declared_marker" in undeclared_state["error"]

# Marker paths are root-confined after symlink resolution.
escape = Path(tempfile.mkdtemp())
write_json(escape / "NEXT_STEP_POLICY.json", {
    "capability_backlog_required": True,
})
outside = Path(tempfile.mkdtemp()) / "outside.py"
outside.write_text("def marker():\n    return True\n", encoding="utf-8")
(escape / "link.py").symlink_to(outside)
write_json(escape / "NEXT_STEP_CAPABILITY_BACKLOG.json", {
    "schema": "zoeos.next-step-capability-backlog.v1",
    "version": "fixture",
    "mode": "advisory_only",
    "candidates": [base_candidate("escaped_marker", ["link.py"])],
})
escape_state = inspect_capability_backlog(escape)
assert escape_state["status"] == "invalid"
assert "completion_marker_escapes_root" in escape_state["error"]

# Legacy marker-only candidates keep the v0.30.9 file-presence contract.
legacy = Path(tempfile.mkdtemp())
write_json(legacy / "NEXT_STEP_POLICY.json", {"capability_backlog_required": True})
(legacy / "done.marker").write_text("done\n", encoding="utf-8")
write_json(legacy / "NEXT_STEP_CAPABILITY_BACKLOG.json", {
    "schema": "zoeos.next-step-capability-backlog.v1",
    "version": "legacy",
    "mode": "advisory_only",
    "candidates": [base_candidate("legacy_marker_only", ["done.marker"])],
})
legacy_state = inspect_capability_backlog(legacy)
assert legacy_state["status"] == "verified"
assert [item["proposal_id"] for item in legacy_state["completed"]] == ["legacy_marker_only"]
assert "completion_evidence" not in legacy_state["completed"][0]

print(json.dumps({
    "v03013_current_completion_evidence_verified": "pass",
    "v03013_future_capability_tracking_forward_compatible": "pass",
    "v03013_marker_presence_alone_not_sufficient": "pass",
    "v03013_json_version_check_accepts_after_upgrade": "pass",
    "v03013_python_ast_symbol_check_does_not_execute_module": "pass",
    "v03013_completion_evidence_deterministic": "pass",
    "v03013_unknown_check_kind_fails_closed": "pass",
    "v03013_undeclared_check_path_fails_closed": "pass",
    "v03013_symlink_escape_fails_closed": "pass",
    "v03013_legacy_marker_only_behavior_preserved": "pass",
    "v03013_completion_evidence_has_no_execution_authority": "pass"
}, indent=2))
