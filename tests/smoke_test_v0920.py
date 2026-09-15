import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zoeos_integration.self_build_handoff import SelfBuildHandoff, SelfBuildHandoffError

builder = SelfBuildHandoff()
kwargs = dict(
    base_version="0.91.0",
    proposed_version="0.92.0",
    base_commit="528a811a1c0af25aacc6a4ea689e2df44961006f",
    artifact_sha256="a" * 64,
    change_summary="Add deterministic next-run build handoff.",
    touched_files=["tests/smoke_test_v0920.py", "zoeos_integration/self_build_handoff.py"],
    test_results=[
        {"test_id": "v091_regression", "status": "passed"},
        {"test_id": "v092_handoff", "status": "passed"},
    ],
    next_step={"proposal_id": "inspect_current_head", "risk": "low", "executable": False},
)

handoff = builder.build(**kwargs)
assert builder.verify(handoff).ok
assert handoff["validation_status"] == "passed"
assert handoff["touched_files"] == sorted(handoff["touched_files"])
assert handoff["executable"] is False
assert handoff["promotion_authority"] is False

again = builder.build(**kwargs)
assert again == handoff

failed = dict(kwargs)
failed["test_results"] = [{"test_id": "v092_handoff", "status": "failed"}]
failed_handoff = builder.build(**failed)
assert builder.verify(failed_handoff).ok
assert failed_handoff["validation_status"] == "failed"

unsafe = dict(kwargs)
unsafe["touched_files"] = ["../outside"]
try:
    builder.build(**unsafe)
    raise AssertionError("path escape accepted")
except SelfBuildHandoffError as exc:
    assert str(exc) == "unsafe_or_empty_touched_files"

authority = dict(handoff)
authority["merge_authority"] = True
authority.pop("handoff_fingerprint")
authority["handoff_fingerprint"] = hashlib.sha256(json.dumps(authority, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
assert "merge_authority_must_be_false" in builder.verify(authority).reasons

false_claim = dict(handoff)
false_claim["claims_promoted"] = True
false_claim.pop("handoff_fingerprint")
false_claim["handoff_fingerprint"] = hashlib.sha256(json.dumps(false_claim, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
assert "claims_promoted_false_claim" in builder.verify(false_claim).reasons

bad_next = dict(kwargs)
bad_next["next_step"] = {"proposal_id": "push_now", "executable": True}
try:
    builder.build(**bad_next)
    raise AssertionError("executable next step accepted")
except SelfBuildHandoffError as exc:
    assert str(exc) == "next_step_must_be_advisory"

print(json.dumps({
    "valid_handoff_verifies": "pass",
    "deterministic_output": "pass",
    "failed_test_preserved_factually": "pass",
    "path_escape_rejected": "pass",
    "authority_escalation_rejected": "pass",
    "false_promotion_claim_rejected": "pass",
    "executable_next_step_rejected": "pass"
}, indent=2))
