import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.distinct_recurrence_promotion_packet import (
    DistinctRecurrencePromotionPacket,
    DistinctRecurrencePromotionPacketError,
)

def canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()

review = {
    "schema_version": 1,
    "component_version": "0.89.0",
    "reviewer_id": "trusted-reviewer",
    "review_decision": "approved",
    "reason_codes": [],
    "ready_for_reviewed_promotion": True,
    "readiness_reasons": [],
    "request_fingerprint": "a" * 64,
    "validation_result_fingerprint": "b" * 64,
    "distinct_recurrence_provenance_bound": True,
    "distinct_recurrence_provenance_fingerprint": "c" * 64,
    "learned_recipe_fingerprint": "d" * 64,
    "distinct_outcome_count": 2,
    "claims_pushed": False,
    "claims_merged": False,
    "claims_promoted": False,
    "push_authority": False,
    "merge_authority": False,
    "promotion_authority": False,
}
review["review_fingerprint"] = hashlib.sha256(
    canonical(review)
).hexdigest()

builder = DistinctRecurrencePromotionPacket()
packet = builder.build(
    review,
    baseline_commit="2183491a17331423afe82e3dcf29b34bae0acfb1",
    target_version="0.90.0",
    component_version="0.90.0",
)

assert builder.verify(packet).ok
assert packet["review_fingerprint"] == review["review_fingerprint"]
assert (
    packet["distinct_recurrence_provenance_fingerprint"]
    == "c" * 64
)
assert packet["distinct_outcome_count"] == 2
assert packet["promotion_authority"] is False
assert packet["claims_promoted"] is False

rejected = dict(review)
rejected["review_decision"] = "rejected"
rejected["reason_codes"] = ["manual_policy_block"]
rejected.pop("review_fingerprint")
rejected["review_fingerprint"] = hashlib.sha256(
    canonical(rejected)
).hexdigest()
try:
    builder.build(
        rejected,
        baseline_commit="2183491a17331423afe82e3dcf29b34bae0acfb1",
        target_version="0.90.0",
        component_version="0.90.0",
    )
    raise AssertionError("rejected review accepted")
except DistinctRecurrencePromotionPacketError as exc:
    assert "approved_review_required" in str(exc)

insufficient = dict(review)
insufficient["distinct_outcome_count"] = 1
insufficient.pop("review_fingerprint")
insufficient["review_fingerprint"] = hashlib.sha256(
    canonical(insufficient)
).hexdigest()
try:
    builder.build(
        insufficient,
        baseline_commit="2183491a17331423afe82e3dcf29b34bae0acfb1",
        target_version="0.90.0",
        component_version="0.90.0",
    )
    raise AssertionError("insufficient recurrence accepted")
except DistinctRecurrencePromotionPacketError as exc:
    assert "minimum_distinct_recurrence_required" in str(exc)

tampered = dict(review)
tampered["learned_recipe_fingerprint"] = "0" * 64
try:
    builder.build(
        tampered,
        baseline_commit="2183491a17331423afe82e3dcf29b34bae0acfb1",
        target_version="0.90.0",
        component_version="0.90.0",
    )
    raise AssertionError("tampered review accepted")
except DistinctRecurrencePromotionPacketError as exc:
    assert "review_fingerprint_mismatch" in str(exc)

check_drift = dict(packet)
check_drift["required_trusted_promoter_checks"] = [
    "baseline_still_matches"
]
check_drift.pop("packet_fingerprint")
check_drift["packet_fingerprint"] = hashlib.sha256(
    canonical(check_drift)
).hexdigest()
assert (
    "trusted_promoter_check_contract_mismatch"
    in builder.verify(check_drift).reasons
)

changed = dict(packet)
changed["distinct_outcome_count"] = 3
assert (
    "packet_fingerprint_mismatch"
    in builder.verify(changed).reasons
)

authority = dict(packet)
authority["merge_authority"] = True
authority.pop("packet_fingerprint")
authority["packet_fingerprint"] = hashlib.sha256(
    canonical(authority)
).hexdigest()
assert (
    "merge_authority_must_be_false"
    in builder.verify(authority).reasons
)

print(json.dumps({
    "approved_review_becomes_packet": "pass",
    "distinct_recurrence_lineage_preserved": "pass",
    "rejected_review_rejected": "pass",
    "insufficient_recurrence_rejected": "pass",
    "tampered_review_rejected": "pass",
    "trusted_promoter_checks_sealed": "pass",
    "packet_tamper_detected": "pass",
    "authority_escalation_rejected": "pass",
    "non_executable_handoff": "pass"
}, indent=2))
