import json
import tempfile
from pathlib import Path

from zoeos_integration.next_step_planner import NextStepPlanner
from zoeos_integration.release_validation_receipt import (
    ReleaseValidationReceiptError,
    build_release_validation_receipt,
    verify_release_validation_receipt,
)

ROOT = Path(__file__).resolve().parents[1]
HEAD = "a" * 40
OTHER_HEAD = "b" * 40
REPOSITORY = "kalitgirl/ZoeOS"
WORKFLOW = "ZoeOS runtime validation"


def build(root=ROOT, **overrides):
    values = {
        "repository": REPOSITORY,
        "workflow_name": WORKFLOW,
        "run_id": 123456,
        "run_number": 607,
        "candidate_head_sha": HEAD,
        "status": "completed",
        "conclusion": "success",
        "event": "pull_request",
    }
    values.update(overrides)
    return build_release_validation_receipt(root, **values)


# Identical trusted validation inputs must create byte-for-byte-equivalent evidence.
receipt_a = build()
receipt_b = build()
assert receipt_a == receipt_b
assert len(receipt_a["fingerprint_sha256"]) == 64
assert receipt_a["candidate_head_sha"] == HEAD
assert receipt_a["validated_successfully"] is True

verification = verify_release_validation_receipt(
    ROOT,
    receipt_a,
    expected_candidate_head_sha=HEAD,
    expected_repository=REPOSITORY,
    expected_workflow_name=WORKFLOW,
)
assert verification["valid_for_stable_packaging"] is True
assert verification["blockers"] == []

# A stale receipt cannot be reused for another candidate head.
stale = verify_release_validation_receipt(
    ROOT,
    receipt_a,
    expected_candidate_head_sha=OTHER_HEAD,
    expected_repository=REPOSITORY,
    expected_workflow_name=WORKFLOW,
)
assert stale["valid_for_stable_packaging"] is False
assert "receipt_candidate_head_mismatch" in stale["blockers"]

# Any mutation of fingerprinted workflow evidence must fail closed.
tampered = dict(receipt_a)
tampered["workflow_run_number"] = 608
tamper_check = verify_release_validation_receipt(
    ROOT,
    tampered,
    expected_candidate_head_sha=HEAD,
    expected_repository=REPOSITORY,
    expected_workflow_name=WORKFLOW,
)
assert tamper_check["valid_for_stable_packaging"] is False
assert "receipt_fingerprint_mismatch" in tamper_check["blockers"]

# Failed or incomplete workflow states are not convertible into success receipts.
for status, conclusion, expected in (
    ("in_progress", "success", "workflow_validation_not_completed"),
    ("completed", "failure", "workflow_validation_not_successful"),
):
    try:
        build(status=status, conclusion=conclusion)
        raise AssertionError("invalid validation state must be rejected")
    except ReleaseValidationReceiptError as exc:
        assert str(exc) == expected

# Policy limits which trusted workflow identities can produce release receipts.
try:
    build(workflow_name="Untrusted build")
    raise AssertionError("unknown workflow must be rejected")
except ReleaseValidationReceiptError as exc:
    assert str(exc) == "workflow_not_allowed_by_receipt_policy"

# The module also fails closed if a local policy escalates execution authority.
fixture = Path(tempfile.mkdtemp())
policy = json.loads((ROOT / "RELEASE_VALIDATION_RECEIPT_POLICY.json").read_text(encoding="utf-8"))
policy["authority"]["may_edit_files"] = True
(fixture / "RELEASE_VALIDATION_RECEIPT_POLICY.json").write_text(json.dumps(policy), encoding="utf-8")
try:
    build(fixture)
    raise AssertionError("authority escalation must be rejected")
except ReleaseValidationReceiptError as exc:
    assert str(exc) == "release_validation_receipt_policy_authority_escalated:may_edit_files"

# Adding the policy + manifest completion markers retires the backlog proposal.
planned = NextStepPlanner(ROOT).propose()
state = planned["state"]
assert state["next_step_backlog_status"] == "verified"
assert "bind_release_validation_receipt" in state["completed_backlog_proposals"]
assert "bind_release_validation_receipt" not in state["pending_backlog_proposals"]
ranked_ids = [planned["recommended"]["proposal_id"]] + [
    item["proposal_id"] for item in planned["alternatives"]
]
assert "bind_release_validation_receipt" not in ranked_ids

# Evidence remains powerless by construction.
assert receipt_a["authority"] == {
    "mode": "advisory_evidence_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}

print(json.dumps({
    "v03010_receipt_deterministic": "pass",
    "v03010_exact_candidate_head_bound": "pass",
    "v03010_stale_candidate_receipt_rejected": "pass",
    "v03010_tampered_receipt_rejected": "pass",
    "v03010_incomplete_or_failed_validation_rejected": "pass",
    "v03010_untrusted_workflow_rejected": "pass",
    "v03010_authority_escalation_rejected": "pass",
    "v03010_completed_backlog_capability_suppressed": "pass",
    "v03010_receipt_has_no_execution_authority": "pass"
}, indent=2))
