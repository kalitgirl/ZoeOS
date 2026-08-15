import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.distinct_recurrence_proof import (
    DistinctRecurrenceProof,
    DistinctRecurrenceProofError,
)

def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()

def receipt(outcome_fp, receipt_seed, *, duplicate=False):
    row = {
        "appended": not duplicate,
        "duplicate": duplicate,
        "sequence": 1 if duplicate else receipt_seed,
        "record_hash": f"{receipt_seed:x}"[-1] * 64,
        "outcome_fingerprint": outcome_fp,
        "distinct_recurrence_provenance_fingerprint": "c" * 64,
        "learned_recipe_fingerprint": "d" * 64,
        "distinct_outcome_count": 2,
        "execution_authority": False,
        "push_authority": False,
        "merge_authority": False,
        "promotion_authority": False,
    }
    row["receipt_fingerprint"] = hashlib.sha256(
        canonical(row)
    ).hexdigest()
    return row

builder = DistinctRecurrenceProof()

r1 = receipt("1" * 64, 1)
r2 = receipt("2" * 64, 2)

proof = builder.build(
    [r1, r2],
    learned_recipe_fingerprint="d" * 64,
    minimum_count=2,
    component_version="0.93.0",
)
assert builder.verify(proof).ok
assert proof["unique_outcome_count"] == 2
assert proof["unique_outcome_fingerprints"] == ["1"*64, "2"*64]
assert proof["replayed_reports_count_as_new_evidence"] is False
assert proof["promotion_authority"] is False

replay = receipt("1" * 64, 3)
try:
    builder.build(
        [r1, replay],
        learned_recipe_fingerprint="d" * 64,
        minimum_count=2,
        component_version="0.93.0",
    )
    raise AssertionError("replayed outcome counted as new evidence")
except DistinctRecurrenceProofError as exc:
    assert "insufficient_unique_outcomes" in str(exc)

try:
    builder.build(
        [r1, r1],
        learned_recipe_fingerprint="d" * 64,
        minimum_count=2,
        component_version="0.93.0",
    )
    raise AssertionError("duplicate receipt accepted")
except DistinctRecurrenceProofError as exc:
    assert "duplicate_receipt_fingerprint" in str(exc)

conflict = receipt("1" * 64, 4)
try:
    builder.build(
        [r1, conflict, r2],
        learned_recipe_fingerprint="d" * 64,
        minimum_count=2,
        component_version="0.93.0",
    )
    raise AssertionError("outcome identity conflict accepted")
except DistinctRecurrenceProofError as exc:
    assert "outcome_identity_conflict" in str(exc)

tampered = dict(r2)
tampered["learned_recipe_fingerprint"] = "e" * 64
try:
    builder.build(
        [r1, tampered],
        learned_recipe_fingerprint="d" * 64,
        minimum_count=2,
        component_version="0.93.0",
    )
    raise AssertionError("tampered receipt accepted")
except DistinctRecurrenceProofError as exc:
    assert "receipt_fingerprint_mismatch" in str(exc)

drift = receipt("3" * 64, 3)
drift["distinct_recurrence_provenance_fingerprint"] = "f" * 64
drift.pop("receipt_fingerprint")
drift["receipt_fingerprint"] = hashlib.sha256(
    canonical(drift)
).hexdigest()
try:
    builder.build(
        [r1, drift],
        learned_recipe_fingerprint="d" * 64,
        minimum_count=2,
        component_version="0.93.0",
    )
    raise AssertionError("provenance drift accepted")
except DistinctRecurrenceProofError as exc:
    assert "distinct_recurrence_provenance_mismatch" in str(exc)

changed = dict(proof)
changed["unique_outcome_count"] = 3
assert (
    "proof_fingerprint_mismatch"
    in builder.verify(changed).reasons
)

authority = dict(proof)
authority["merge_authority"] = True
authority.pop("proof_fingerprint")
authority["proof_fingerprint"] = hashlib.sha256(
    canonical(authority)
).hexdigest()
assert (
    "merge_authority_must_be_false"
    in builder.verify(authority).reasons
)

print(json.dumps({
    "two_unique_outcomes_create_proof": "pass",
    "replayed_outcome_does_not_increase_recurrence": "pass",
    "duplicate_receipt_rejected": "pass",
    "outcome_identity_conflict_rejected": "pass",
    "tampered_receipt_rejected": "pass",
    "provenance_drift_rejected": "pass",
    "proof_tamper_detected": "pass",
    "authority_escalation_rejected": "pass"
}, indent=2))
