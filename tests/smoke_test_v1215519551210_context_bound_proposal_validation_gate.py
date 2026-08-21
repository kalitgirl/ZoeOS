import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.context_bound_proposal_validation_gate import (
    ContextBoundProposalValidationGate,
    ContextBoundProposalValidationGateError,
)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def context(head="a" * 40, branch="agent/evolution"):
    value = {
        "schema_version": 1,
        "component_version": "12.8",
        "record_kind": "zoeos_learning_informed_proposal_context",
        "source_self_state_fingerprint": "1" * 64,
        "source_learning_summary_fingerprint": "2" * 64,
        "head_sha": head,
        "current_branch": branch,
        "clean_repository": True,
        "protected_branch": False,
        "blockers": [],
        "historical_success_count": 4,
        "historical_failure_count": 1,
        "historical_failure_rate": 0.2,
        "reusable_rules": ["require tests"],
        "proposal_posture": "normal",
        "new_proposal_permitted": True,
        "next_safe_action": "small",
        "read_only_context": True,
        "execution_authorized": False,
        "code_modified": False,
        "repository_action_performed": False,
        "network_action_performed": False,
        "project_command_executed": False,
        "commit_created": False,
        "push_performed": False,
    }
    value["proposal_context_fingerprint"] = hashlib.sha256(canonical(value)).hexdigest()
    return value


def ranking(ctx=None):
    ctx = ctx or context()
    candidate = {
        "candidate_id": "small",
        "title": "Small reversible",
        "confidence": 0.9,
        "reversibility": 1.0,
        "testability": 1.0,
        "adaptive_risk": 0.2,
        "required_tests": ["smoke", "integrity"],
        "rollback_plan": "remove additive files",
        "touches_invariants": [],
        "score": 0.8,
    }
    value = {
        "schema_version": 1,
        "component_version": "12.9",
        "record_kind": "zoeos_context_bound_proposal_ranking",
        "source_proposal_context_fingerprint": ctx["proposal_context_fingerprint"],
        "head_sha": ctx["head_sha"],
        "current_branch": ctx["current_branch"],
        "ranked_candidates": [candidate],
        "selected_candidate": candidate,
        "ranking_only": True,
        "execution_authorized": False,
        "code_modified": False,
        "repository_action_performed": False,
        "network_action_performed": False,
        "project_command_executed": False,
    }
    value["context_bound_ranking_fingerprint"] = hashlib.sha256(canonical(value)).hexdigest()
    return value


gate = ContextBoundProposalValidationGate()
ctx = context()
ranked = ranking(ctx)
decision = gate.validate(ctx, ranked, component_version="1.21.5.5.19.55.12.10")
assert gate.verify(decision).ok
assert gate.validate(ctx, ranked, component_version="1.21.5.5.19.55.12.10")["context_bound_validation_fingerprint"] == decision["context_bound_validation_fingerprint"]

stale = context(head="b" * 40)
try:
    gate.validate(stale, ranked, component_version="1.21.5.5.19.55.12.10")
    raise AssertionError
except ContextBoundProposalValidationGateError as exc:
    assert "ranking_not_bound_to_context" in str(exc)

head_drift = ranking(ctx)
head_drift["head_sha"] = "b" * 40
head_drift.pop("context_bound_ranking_fingerprint")
head_drift["context_bound_ranking_fingerprint"] = hashlib.sha256(canonical(head_drift)).hexdigest()
try:
    gate.validate(ctx, head_drift, component_version="1.21.5.5.19.55.12.10")
    raise AssertionError
except ContextBoundProposalValidationGateError as exc:
    assert "head_sha_context_drift" in str(exc)

for key, value, needle in [
    ("adaptive_risk", 0.61, "adaptive_risk_above_threshold"),
    ("confidence", 0.54, "confidence_below_threshold"),
    ("reversibility", 0.69, "reversibility_below_threshold"),
    ("testability", 0.74, "testability_below_threshold"),
]:
    modified = ranking(ctx)
    modified["selected_candidate"] = dict(modified["selected_candidate"])
    modified["selected_candidate"][key] = value
    modified["ranked_candidates"] = [modified["selected_candidate"]]
    modified.pop("context_bound_ranking_fingerprint")
    modified["context_bound_ranking_fingerprint"] = hashlib.sha256(canonical(modified)).hexdigest()
    try:
        gate.validate(ctx, modified, component_version="1.21.5.5.19.55.12.10")
        raise AssertionError
    except ContextBoundProposalValidationGateError as exc:
        assert needle in str(exc)

protected = ranking(ctx)
protected["selected_candidate"] = dict(protected["selected_candidate"])
protected["selected_candidate"]["touches_invariants"] = ["single_zoe_avatar"]
protected["ranked_candidates"] = [protected["selected_candidate"]]
protected.pop("context_bound_ranking_fingerprint")
protected["context_bound_ranking_fingerprint"] = hashlib.sha256(canonical(protected)).hexdigest()
try:
    gate.validate(ctx, protected, component_version="1.21.5.5.19.55.12.10")
    raise AssertionError
except ContextBoundProposalValidationGateError as exc:
    assert "protected_invariant_change_forbidden" in str(exc)

tampered = ranking(ctx)
tampered["selected_candidate"]["title"] = "tampered"
try:
    gate.validate(ctx, tampered, component_version="1.21.5.5.19.55.12.10")
    raise AssertionError
except ContextBoundProposalValidationGateError as exc:
    assert "context_bound_ranking_fingerprint_mismatch" in str(exc)

changed = dict(decision)
changed["execution_authorized"] = True
assert "context_bound_validation_fingerprint_mismatch" in gate.verify(changed).reasons

print(json.dumps({
    "valid_context_bound_ranking_validated": "pass",
    "deterministic_validation": "pass",
    "stale_context_rejected": "pass",
    "head_drift_rejected": "pass",
    "risk_threshold_enforced": "pass",
    "confidence_threshold_enforced": "pass",
    "reversibility_threshold_enforced": "pass",
    "testability_threshold_enforced": "pass",
    "single_zoe_invariant_enforced": "pass",
    "ranking_tamper_rejected": "pass",
    "decision_tamper_detected": "pass"
}, indent=2))
