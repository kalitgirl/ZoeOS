import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.proof_bound_preflight_provenance import (
    ProofBoundPreflightProvenance,
    ProofBoundPreflightProvenanceError,
)

def canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()

PROOF = "a" * 64
RECURRENCE_PROV = "b" * 64
RECIPE_FP = "c" * 64

prepared = {
    "proof_bound_recipe_preflight": True,
    "catalog_fingerprint": "d" * 64,
    "distinct_recurrence_proof_fingerprint": PROOF,
    "distinct_recurrence_provenance_fingerprint": RECURRENCE_PROV,
    "distinct_recurrence_unique_outcome_count": 2,
    "learned_recipe_fingerprint": RECIPE_FP,
    "planner": {
        "recommended": {
            "proposal_id": "sealed-regression",
            "source":
                "verified_deduped_outcome_learning_reviewed_binding",
            "reviewed_deduped_outcome_binding_applied": True,
            "proof_bound_reviewed_recipe_binding": True,
            "distinct_recurrence_proof_bound_to_reviewed_recipe": True,
            "distinct_recurrence_proof_fingerprint": PROOF,
            "distinct_recurrence_provenance_fingerprint":
                RECURRENCE_PROV,
            "distinct_recurrence_unique_outcome_count": 2,
            "learned_recipe_fingerprint": RECIPE_FP,
            "executable": False,
            "advisory_only": True,
        }
    },
    "recipe": {
        "proposal_id": "sealed-regression",
        "touched_files": [
            "tests/regression.py",
            "zoeos_integration/target.py",
        ],
        "required_tests": ["compile", "smoke"],
    },
    "preflight": {
        "plan": {
            "proposal_id": "sealed-regression",
            "touched_files": [
                "tests/regression.py",
                "zoeos_integration/target.py",
            ],
            "required_tests": ["compile", "smoke"],
        },
        "report": {
            "ready_to_stage": True,
            "snapshot_fingerprint": "e" * 64,
            "plan_fingerprint": "f" * 64,
        },
    },
    "execution_authority": False,
    "staging_authority": False,
    "push_authority": False,
    "merge_authority": False,
    "promotion_authority": False,
}

builder = ProofBoundPreflightProvenance()
record = builder.build(
    prepared,
    component_version="0.97.0",
)

assert builder.verify(record).ok
assert record["distinct_recurrence_proof_fingerprint"] == PROOF
assert (
    record["distinct_recurrence_provenance_fingerprint"]
    == RECURRENCE_PROV
)
assert record["distinct_recurrence_unique_outcome_count"] == 2
assert record["learned_recipe_fingerprint"] == RECIPE_FP
assert record["preflight_ready_to_stage"] is True
assert record["touched_files"] == [
    "tests/regression.py",
    "zoeos_integration/target.py",
]
assert record["required_tests"] == ["compile", "smoke"]

bad = json.loads(json.dumps(prepared))
bad["planner"]["recommended"][
    "distinct_recurrence_proof_fingerprint"
] = "0" * 64
try:
    builder.build(bad, component_version="0.97.0")
    raise AssertionError("proof drift accepted")
except ProofBoundPreflightProvenanceError as exc:
    assert "proof_fingerprint_handoff_mismatch" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["distinct_recurrence_unique_outcome_count"] = 1
bad["planner"]["recommended"][
    "distinct_recurrence_unique_outcome_count"
] = 1
try:
    builder.build(bad, component_version="0.97.0")
    raise AssertionError("insufficient recurrence accepted")
except ProofBoundPreflightProvenanceError as exc:
    assert "minimum_distinct_recurrence_required" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["preflight"]["plan"]["touched_files"] = [
    "zoeos_integration/other.py"
]
try:
    builder.build(bad, component_version="0.97.0")
    raise AssertionError("file scope drift accepted")
except ProofBoundPreflightProvenanceError as exc:
    assert "recipe_plan_files_mismatch" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["preflight"]["plan"]["required_tests"] = ["smoke"]
try:
    builder.build(bad, component_version="0.97.0")
    raise AssertionError("test scope drift accepted")
except ProofBoundPreflightProvenanceError as exc:
    assert "recipe_plan_tests_mismatch" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["recipe"]["touched_files"] = ["../outside.py"]
try:
    builder.build(bad, component_version="0.97.0")
    raise AssertionError("path escape accepted")
except ProofBoundPreflightProvenanceError as exc:
    assert str(exc) == "provenance_path_escape"

changed = dict(record)
changed["learned_recipe_fingerprint"] = "9" * 64
assert (
    "provenance_fingerprint_mismatch"
    in builder.verify(changed).reasons
)

authority = dict(record)
authority["merge_authority"] = True
authority.pop("provenance_fingerprint")
authority["provenance_fingerprint"] = hashlib.sha256(
    canonical(authority)
).hexdigest()
assert (
    "merge_authority_must_be_false"
    in builder.verify(authority).reasons
)

print(json.dumps({
    "proof_bound_preflight_provenance_created": "pass",
    "proof_identity_preserved": "pass",
    "recurrence_provenance_preserved": "pass",
    "unique_outcome_count_preserved": "pass",
    "insufficient_recurrence_rejected": "pass",
    "file_scope_drift_rejected": "pass",
    "test_scope_drift_rejected": "pass",
    "path_escape_rejected": "pass",
    "provenance_tamper_detected": "pass",
    "authority_escalation_rejected": "pass"
}, indent=2))
