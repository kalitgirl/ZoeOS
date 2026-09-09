import json
from pathlib import Path

from zoeos_integration.next_step_proposal import (
    NextStepProposalError,
    build_next_step_proposal,
    materialize_next_step_proposal,
    verify_next_step_proposal,
)

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / "NEXT_STEP_PROPOSAL.json"
BACKLOG = ROOT / "NEXT_STEP_CAPABILITY_BACKLOG.json"
POLICY = ROOT / "NEXT_STEP_PROPOSAL_POLICY.json"

first = build_next_step_proposal(ROOT)
second = build_next_step_proposal(ROOT)
assert first == second
assert first["schema"] == "zoeos.next-step-proposal.v1"
assert first["component_version"] == "0.30.14"
assert first["fingerprint_sha256"] == second["fingerprint_sha256"]
assert first["recommended"]["executable"] is False
assert first["planner_evidence"]["authority"]["may_execute_commands"] is False
assert first["planner_evidence"]["authority"]["may_edit_files"] is False
assert first["planner_evidence"]["authority"]["may_stage_or_push"] is False
assert first["planner_evidence"]["authority"]["may_merge"] is False
assert first["planner_evidence"]["authority"]["may_promote"] is False

checked_in = verify_next_step_proposal(ROOT)
assert checked_in["ok"] is True
assert checked_in["fingerprint_sha256"] == first["fingerprint_sha256"]
assert checked_in["recommended_proposal_id"] == first["recommended"]["proposal_id"]

proposal_before = PROPOSAL.read_bytes() if PROPOSAL.exists() else None
backlog_before = BACKLOG.read_bytes()
policy_before = POLICY.read_bytes()
try:
    materialized = materialize_next_step_proposal(ROOT)
    assert materialized["output_file"] == "NEXT_STEP_PROPOSAL.json"
    verified = verify_next_step_proposal(ROOT)
    assert verified["ok"] is True
    assert verified["fingerprint_sha256"] == materialized["proposal"]["fingerprint_sha256"]
    assert verified["recommended_proposal_id"] == materialized["proposal"]["recommended"]["proposal_id"]

    backlog = json.loads(backlog_before)
    backlog["candidates"][-1]["score"] = int(backlog["candidates"][-1]["score"]) - 1
    BACKLOG.write_text(json.dumps(backlog, indent=2) + "\n", encoding="utf-8")
    try:
        verify_next_step_proposal(ROOT)
    except NextStepProposalError as exc:
        assert str(exc) == "next_step_proposal_source_drift"
    else:
        raise AssertionError("planner-evidence drift must invalidate a materialized proposal")
    BACKLOG.write_bytes(backlog_before)

    policy = json.loads(policy_before)
    policy["output_file"] = "../outside.json"
    POLICY.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    try:
        build_next_step_proposal(ROOT)
    except NextStepProposalError as exc:
        assert str(exc) == "next_step_proposal_output_must_be_root_local_file"
    else:
        raise AssertionError("path-escaping proposal output must fail closed")
finally:
    BACKLOG.write_bytes(backlog_before)
    POLICY.write_bytes(policy_before)
    if proposal_before is None:
        try:
            PROPOSAL.unlink()
        except FileNotFoundError:
            pass
    else:
        PROPOSAL.write_bytes(proposal_before)

print("V03014_GENERATED_PROPOSAL=" + json.dumps(first, sort_keys=True, separators=(",", ":")))
print(json.dumps({
    "v03014_proposal_generation_deterministic": "pass",
    "v03014_checked_in_proposal_is_fresh": "pass",
    "v03014_materialized_proposal_revalidates": "pass",
    "v03014_planner_evidence_drift_rejected": "pass",
    "v03014_output_path_escape_rejected": "pass",
    "v03014_proposal_remains_advisory": "pass"
}, indent=2))
