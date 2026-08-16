import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.deduped_outcome_preflight_provenance import (
    DedupedOutcomePreflightProvenance,
    DedupedOutcomePreflightProvenanceError,
)

def canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()

def ledger(records):
    previous = "GENESIS"
    out = []
    for seq, raw in enumerate(records, start=1):
        row = {
            "schema_version": 1,
            "sequence": seq,
            "outcome": raw["outcome"],
            "failed_checks": list(raw.get("failed_checks") or []),
            "packet_fingerprint": raw.get("packet_fingerprint", "9"*64),
            "learned_recipe_fingerprint":
                raw["learned_recipe_fingerprint"],
            "outcome_fingerprint": raw["outcome_fingerprint"],
            "previous_hash": previous,
        }
        row["record_hash"] = hashlib.sha256(
            canonical(row)
        ).hexdigest()
        previous = row["record_hash"]
        out.append(row)
    return out

prepared = {
    "deduped_outcome_recipe_preflight": True,
    "dedupe_contract": "outcome_fingerprint",
    "original_learned_proposal_id":
        "harden_deduped_recipe_aaaaaaaaaaaa_promotion_release_not_observed",
    "learned_recipe_fingerprint": "a" * 64,
    "learned_failure_key": "promotion_release_not_observed",
    "planner": {
        "recommended": {
            "proposal_id":
                "harden_promotion_promotion_release_not_observed",
            "original_learned_proposal_id":
                "harden_deduped_recipe_aaaaaaaaaaaa_promotion_release_not_observed",
            "source":
                "verified_deduped_outcome_learning_reviewed_binding",
            "learning_scope": "learned_recipe",
            "dedupe_contract": "outcome_fingerprint",
            "reviewed_deduped_outcome_binding_applied": True,
            "reviewed_deduped_outcome_binding_recipe_fingerprint":
                "a" * 64,
            "reviewed_deduped_outcome_binding_failure_key":
                "promotion_release_not_observed",
            "executable": False,
            "advisory_only": True,
        }
    },
    "recipe": {
        "proposal_id":
            "harden_promotion_promotion_release_not_observed",
        "touched_files": [
            "tests/smoke_test_v0770.py",
            "zoeos_integration/outcome_promotion_result.py",
        ],
        "required_tests": ["compile", "smoke"],
    },
    "preflight": {
        "plan": {
            "proposal_id":
                "harden_promotion_promotion_release_not_observed",
            "touched_files": [
                "tests/smoke_test_v0770.py",
                "zoeos_integration/outcome_promotion_result.py",
            ],
            "required_tests": ["compile", "smoke"],
        },
        "report": {
            "ready_to_stage": True,
            "snapshot_fingerprint": "b" * 64,
            "plan_fingerprint": "c" * 64,
        },
    },
    "execution_authority": False,
    "staging_authority": False,
    "push_authority": False,
    "merge_authority": False,
    "promotion_authority": False,
}

records = ledger([
    {
        "outcome": "failed",
        "failed_checks": ["promotion_release_not_observed"],
        "learned_recipe_fingerprint": "a" * 64,
        "outcome_fingerprint": "1" * 64,
    },
    {
        "outcome": "failed",
        "failed_checks": ["promotion_release_not_observed"],
        "learned_recipe_fingerprint": "a" * 64,
        "outcome_fingerprint": "2" * 64,
    },
])

builder = DedupedOutcomePreflightProvenance()
sealed = builder.build(
    prepared,
    records,
    component_version="0.83.0",
)
assert builder.verify(sealed).ok
assert sealed["distinct_outcome_count"] == 2
assert sealed["source_outcome_fingerprints"] == [
    "1" * 64,
    "2" * 64,
]
assert sealed["dedupe_contract"] == "outcome_fingerprint"
assert sealed["execution_authority"] is False
assert sealed["promotion_authority"] is False

duplicate_records = ledger([
    {
        "outcome": "failed",
        "failed_checks": ["promotion_release_not_observed"],
        "learned_recipe_fingerprint": "a" * 64,
        "outcome_fingerprint": "1" * 64,
    },
    {
        "outcome": "failed",
        "failed_checks": ["promotion_release_not_observed"],
        "learned_recipe_fingerprint": "a" * 64,
        "outcome_fingerprint": "1" * 64,
    },
])
try:
    builder.build(
        prepared,
        duplicate_records,
        component_version="0.83.0",
    )
    raise AssertionError("duplicate factual outcome accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert "learning_duplicate_outcome_fingerprint" in str(exc)

tampered = json.loads(json.dumps(records))
tampered[0]["failed_checks"] = ["other"]
try:
    builder.build(
        prepared,
        tampered,
        component_version="0.83.0",
    )
    raise AssertionError("tampered learning chain accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert "learning_record_hash_mismatch" in str(exc)

mixed = ledger([
    {
        "outcome": "failed",
        "failed_checks": ["promotion_release_not_observed"],
        "learned_recipe_fingerprint": "a" * 64,
        "outcome_fingerprint": "3" * 64,
    },
    {
        "outcome": "failed",
        "failed_checks": ["promotion_ref_mismatch"],
        "learned_recipe_fingerprint": "a" * 64,
        "outcome_fingerprint": "4" * 64,
    },
])
try:
    builder.build(
        prepared,
        mixed,
        component_version="0.83.0",
    )
    raise AssertionError("insufficient recurrence accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert "insufficient_distinct_factual_recurrence" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["preflight"]["plan"]["required_tests"] = ["smoke"]
try:
    builder.build(
        bad,
        records,
        component_version="0.83.0",
    )
    raise AssertionError("test scope drift accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert "recipe_plan_tests_mismatch" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["preflight"]["plan"]["touched_files"] = [
    "zoeos_integration/other.py"
]
try:
    builder.build(
        bad,
        records,
        component_version="0.83.0",
    )
    raise AssertionError("file scope drift accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert "recipe_plan_files_mismatch" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["planner"]["recommended"]["source"] = (
    "verified_deduped_promotion_outcome_learning"
)
try:
    builder.build(
        bad,
        records,
        component_version="0.83.0",
    )
    raise AssertionError("unreviewed advice accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert "reviewed_deduped_binding_source_required" in str(exc)

bad = json.loads(json.dumps(prepared))
bad["recipe"]["touched_files"] = ["../outside.py"]
try:
    builder.build(
        bad,
        records,
        component_version="0.83.0",
    )
    raise AssertionError("path escape accepted")
except DedupedOutcomePreflightProvenanceError as exc:
    assert str(exc) == "provenance_path_escape"

changed = dict(sealed)
changed["learned_failure_key"] = "evil"
assert (
    "provenance_fingerprint_mismatch"
    in builder.verify(changed).reasons
)

authority = dict(sealed)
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
    "distinct_recurrence_provenance_sealed": "pass",
    "duplicate_outcome_replay_rejected": "pass",
    "tampered_learning_chain_rejected": "pass",
    "insufficient_distinct_recurrence_rejected": "pass",
    "recipe_plan_test_drift_rejected": "pass",
    "recipe_plan_file_drift_rejected": "pass",
    "unreviewed_advice_rejected": "pass",
    "path_escape_rejected": "pass",
    "outer_tamper_detected": "pass",
    "authority_escalation_rejected": "pass"
}, indent=2))
