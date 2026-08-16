import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.distinct_recurrence_promotion_review import (
    DistinctRecurrencePromotionReviewRecorder,
    DistinctRecurrencePromotionReviewError,
)

def canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()

readiness = {
    "ready_for_reviewed_promotion": True,
    "reasons": [],
    "request_fingerprint": "a" * 64,
    "validation_result_fingerprint": "b" * 64,
    "distinct_recurrence_provenance_fingerprint": "c" * 64,
    "learned_recipe_fingerprint": "d" * 64,
    "distinct_outcome_count": 2,
    "merge_authority": False,
    "promotion_authority": False,
}

recorder = DistinctRecurrencePromotionReviewRecorder()

approved = recorder.build(
    readiness,
    reviewer_id="trusted-reviewer",
    decision="approved",
    component_version="0.89.0",
)
assert recorder.verify(approved).ok
assert approved["review_decision"] == "approved"
assert approved["distinct_outcome_count"] == 2
assert (
    approved["distinct_recurrence_provenance_fingerprint"]
    == "c" * 64
)
assert approved["promotion_authority"] is False

rejected = recorder.build(
    readiness,
    reviewer_id="trusted-reviewer",
    decision="rejected",
    reason_codes=["manual_policy_block"],
    component_version="0.89.0",
)
assert recorder.verify(rejected).ok
assert rejected["reason_codes"] == ["manual_policy_block"]

blocked = dict(readiness)
blocked["ready_for_reviewed_promotion"] = False
blocked["reasons"] = ["validation_not_passed"]
try:
    recorder.build(
        blocked,
        reviewer_id="trusted-reviewer",
        decision="approved",
        component_version="0.89.0",
    )
    raise AssertionError("blocked readiness approved")
except DistinctRecurrencePromotionReviewError as exc:
    assert "clean_readiness_required" in str(exc)

try:
    recorder.build(
        readiness,
        reviewer_id="trusted-reviewer",
        decision="rejected",
        component_version="0.89.0",
    )
    raise AssertionError("rejection without reason accepted")
except DistinctRecurrencePromotionReviewError as exc:
    assert "rejection_reason_required" in str(exc)

for key in (
    "request_fingerprint",
    "validation_result_fingerprint",
    "distinct_recurrence_provenance_fingerprint",
    "learned_recipe_fingerprint",
):
    bad = dict(readiness)
    bad[key] = None
    try:
        recorder.build(
            bad,
            reviewer_id="trusted-reviewer",
            decision="approved",
            component_version="0.89.0",
        )
        raise AssertionError(key + " missing accepted")
    except DistinctRecurrencePromotionReviewError as exc:
        assert "readiness_" + key + "_required" in str(exc)

replay = dict(readiness)
replay["distinct_outcome_count"] = 1
try:
    recorder.build(
        replay,
        reviewer_id="trusted-reviewer",
        decision="approved",
        component_version="0.89.0",
    )
    raise AssertionError("insufficient recurrence accepted")
except DistinctRecurrencePromotionReviewError as exc:
    assert "minimum_distinct_recurrence_required" in str(exc)

tampered = dict(approved)
tampered["learned_recipe_fingerprint"] = "0" * 64
assert (
    "review_fingerprint_mismatch"
    in recorder.verify(tampered).reasons
)

authority = dict(approved)
authority["merge_authority"] = True
authority.pop("review_fingerprint")
authority["review_fingerprint"] = hashlib.sha256(
    canonical(authority)
).hexdigest()
assert (
    "merge_authority_must_be_false"
    in recorder.verify(authority).reasons
)

event = recorder.learning_event(rejected)
assert event["outcome"] == "rejected"
assert event["failed_checks"] == ["manual_policy_block"]
assert event["distinct_outcome_count"] == 2
raw = json.dumps(event)
assert "reviewer_id" not in raw

print(json.dumps({
    "approved_review_preserves_distinct_recurrence": "pass",
    "rejected_review_preserves_distinct_recurrence": "pass",
    "blocked_readiness_cannot_be_approved": "pass",
    "rejection_reason_required": "pass",
    "missing_lineage_rejected": "pass",
    "insufficient_recurrence_rejected": "pass",
    "review_tamper_detected": "pass",
    "authority_escalation_rejected": "pass",
    "privacy_minimised_learning_event": "pass"
}, indent=2))
