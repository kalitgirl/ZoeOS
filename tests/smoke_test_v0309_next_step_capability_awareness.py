import json
import tempfile
from pathlib import Path

from zoeos_integration.next_step_capabilities import inspect_capability_backlog
from zoeos_integration.next_step_planner import NextStepPlanner, build_planner_evidence
from zoeos_integration.self_build_readiness import build_self_build_readiness
from zoeos_integration.self_build_readiness_verifier import verify_self_build_readiness

ROOT = Path(__file__).resolve().parents[1]


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def candidate(proposal_id, markers, score=70):
    return {
        "proposal_id": proposal_id,
        "title": proposal_id.replace("_", " ").title(),
        "reason": "bounded capability test",
        "risk": "low",
        "success_condition": "deterministic completion evidence",
        "required_inputs": [],
        "completion_markers": markers,
        "score": score,
        "executable": False,
    }


def make_fixture():
    root = Path(tempfile.mkdtemp())
    write_json(root / "SELF_INSPECTION_MANIFEST.json", {
        "version": "fixture",
        "inspect_before_change": ["NEXT_STEP_POLICY.json"],
        "required_validation": [],
    })
    write_json(root / "NEXT_STEP_POLICY.json", {
        "version": "0.7.0",
        "mode": "advisory_only",
        "capability_backlog": "NEXT_STEP_CAPABILITY_BACKLOG.json",
        "capability_backlog_required": True,
    })
    (root / "already.done").write_text("done", encoding="utf-8")
    write_json(root / "NEXT_STEP_CAPABILITY_BACKLOG.json", {
        "schema": "zoeos.next-step-capability-backlog.v1",
        "version": "fixture",
        "mode": "advisory_only",
        "candidates": [
            candidate("already_complete", ["already.done"], 90),
            candidate("still_pending", ["future.done"], 80),
        ],
    })
    return root


# Current ZoeOS must not keep recommending capabilities already present.
current = NextStepPlanner(ROOT).propose()
current_ids = [current["recommended"]["proposal_id"]] + [
    item["proposal_id"] for item in current["alternatives"]
]
assert current["state"]["next_step_backlog_status"] == "verified"
for completed_id in (
    "add_project_state_snapshot",
    "add_dry_run_change_plan",
    "add_capability_aware_next_step_planner",
    "bind_release_validation_receipt",
):
    assert completed_id in current["state"]["completed_backlog_proposals"]
    assert completed_id not in current_ids
assert "bind_release_validation_receipt" not in current["state"]["pending_backlog_proposals"]

# A completed candidate is suppressed and the pending candidate remains eligible.
fixture = make_fixture()
planned = NextStepPlanner(fixture).propose()
assert planned["recommended"]["proposal_id"] == "still_pending"
assert planned["recommended"]["source"] == "capability_backlog"
assert "already_complete" in planned["state"]["completed_backlog_proposals"]
assert "still_pending" in planned["state"]["pending_backlog_proposals"]
assert planned["recommended"]["executable"] is False

# Duplicate IDs fail closed into a repair proposal instead of influencing ranking.
duplicate = make_fixture()
payload = json.loads((duplicate / "NEXT_STEP_CAPABILITY_BACKLOG.json").read_text(encoding="utf-8"))
payload["candidates"].append(candidate("still_pending", ["other.done"], 99))
write_json(duplicate / "NEXT_STEP_CAPABILITY_BACKLOG.json", payload)
duplicate_plan = NextStepPlanner(duplicate).propose()
assert duplicate_plan["state"]["next_step_backlog_status"] == "invalid"
assert duplicate_plan["recommended"]["proposal_id"] == "repair_next_step_capability_backlog"
assert "duplicate_proposal_id" in duplicate_plan["state"]["next_step_backlog_error"]

# Completion markers cannot escape the project root.
unsafe = make_fixture()
payload = json.loads((unsafe / "NEXT_STEP_CAPABILITY_BACKLOG.json").read_text(encoding="utf-8"))
payload["candidates"] = [candidate("unsafe_candidate", ["../escape.done"], 99)]
write_json(unsafe / "NEXT_STEP_CAPABILITY_BACKLOG.json", payload)
unsafe_state = inspect_capability_backlog(unsafe)
assert unsafe_state["status"] == "invalid"
assert "unsafe_completion_marker" in unsafe_state["error"]

# Legacy fixtures without a policy-required backlog retain the historical static path.
legacy = Path(tempfile.mkdtemp())
write_json(legacy / "SELF_INSPECTION_MANIFEST.json", {
    "version": "legacy",
    "inspect_before_change": [],
    "required_validation": [],
})
legacy_plan = NextStepPlanner(legacy).propose()
assert legacy_plan["state"]["next_step_backlog_status"] == "absent"
assert legacy_plan["recommended"]["proposal_id"] == "add_project_state_snapshot"

# Planner evidence is deterministic and is rebound at the readiness handoff boundary.
fixture_a = make_fixture()
proposal_a = NextStepPlanner(fixture_a).propose()
proposal_b = NextStepPlanner(fixture_a).propose()
assert proposal_a == proposal_b
assert build_planner_evidence(proposal_a) == build_planner_evidence(proposal_b)

baseline = "a" * 40
packet = build_self_build_readiness(
    fixture_a,
    system_version="0.30.9",
    baseline_commit_sha=baseline,
)
assert packet["ready_for_self_change_preflight"] is True
assert packet["next_step_planner_evidence"]["recommended_proposal_id"] == "still_pending"
verified = verify_self_build_readiness(
    fixture_a,
    packet,
    expected_baseline_commit_sha=baseline,
)
assert verified["ready_for_self_change_preflight_handoff"] is True
assert verified["next_step_planner_evidence_current"] is True

# Backlog drift is not part of the legacy control snapshot, so explicit planner-evidence
# revalidation must catch it rather than letting a stale recommendation cross handoff.
changed = json.loads((fixture_a / "NEXT_STEP_CAPABILITY_BACKLOG.json").read_text(encoding="utf-8"))
changed["candidates"][1]["score"] = 81
write_json(fixture_a / "NEXT_STEP_CAPABILITY_BACKLOG.json", changed)
drifted = verify_self_build_readiness(
    fixture_a,
    packet,
    expected_baseline_commit_sha=baseline,
)
assert drifted["ready_for_self_change_preflight_handoff"] is False
assert "next_step_planner_evidence_drift" in drifted["blockers"]

# Planner evidence remains advisory-only.
authority = packet["next_step_planner_evidence"]["authority"]
assert authority == {
    "mode": "advisory_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}

print(json.dumps({
    "v0309_current_planner_skips_completed_capabilities": "pass",
    "v0309_pending_backlog_candidate_ranked": "pass",
    "v0309_duplicate_proposal_id_rejected": "pass",
    "v0309_unsafe_completion_marker_rejected": "pass",
    "v0309_legacy_missing_backlog_preserved": "pass",
    "v0309_capability_aware_planning_deterministic": "pass",
    "v0309_readiness_binds_planner_evidence": "pass",
    "v0309_planner_evidence_drift_blocks_handoff": "pass",
    "v0309_planner_remains_advisory_only": "pass"
}, indent=2))
