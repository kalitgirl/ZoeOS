from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

SCHEMA_VERSION = 1
ALLOWED_DECISIONS = frozenset({"approved", "rejected"})

class PromotionReviewError(ValueError):
    pass

@dataclass(frozen=True)
class PromotionReviewVerification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class SealedPromotionReview:
    """
    Record a trusted review of a v0.34 PromotionReadinessDecision.

    This component records review truth only. It never pushes, merges, updates
    refs, publishes releases, or grants itself promotion authority.
    """

    def build(self, readiness_decision, *, reviewer_id, decision, reason_codes=()):
        readiness = dict(
            readiness_decision.to_dict()
            if hasattr(readiness_decision, "to_dict")
            else readiness_decision or {}
        )
        reasons = []

        reviewer_id = str(reviewer_id or "").strip()
        review_decision = str(decision or "").strip().lower()
        codes = tuple(sorted(dict.fromkeys(str(x).strip() for x in reason_codes if str(x).strip())))

        if not reviewer_id:
            reasons.append("reviewer_id_required")
        if review_decision not in ALLOWED_DECISIONS:
            reasons.append("invalid_review_decision")

        ready = readiness.get("ready_for_reviewed_promotion") is True
        readiness_reasons = tuple(readiness.get("reasons") or ())
        if review_decision == "approved":
            if not ready:
                reasons.append("cannot_approve_blocked_readiness")
            if readiness_reasons:
                reasons.append("cannot_approve_with_readiness_reasons")
        elif review_decision == "rejected":
            if not codes:
                reasons.append("rejection_reason_required")

        if readiness.get("merge_authority") is not False:
            reasons.append("readiness_merge_authority_must_be_false")
        if readiness.get("promotion_authority") is not False:
            reasons.append("readiness_promotion_authority_must_be_false")

        for key in ("request_fingerprint", "result_fingerprint", "baseline_commit", "target_branch"):
            if not readiness.get(key):
                reasons.append("readiness_" + key + "_required")

        required_tests = tuple(str(x) for x in (readiness.get("required_test_ids") or ()))
        if not required_tests:
            reasons.append("readiness_required_tests_missing")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise PromotionReviewError("|".join(reasons))

        record = {
            "schema_version": SCHEMA_VERSION,
            "component_version": "0.35.0",
            "reviewer_id": reviewer_id,
            "review_decision": review_decision,
            "reason_codes": list(codes),
            "ready_for_reviewed_promotion": ready,
            "readiness_reasons": list(readiness_reasons),
            "request_fingerprint": readiness["request_fingerprint"],
            "result_fingerprint": readiness["result_fingerprint"],
            "baseline_commit": readiness["baseline_commit"],
            "target_branch": readiness["target_branch"],
            "required_test_ids": list(required_tests),
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        record["review_fingerprint"] = _sha256(_canonical(record))
        return record

    @staticmethod
    def verify(record):
        record = dict(record or {})
        reasons = []
        expected = record.get("review_fingerprint")
        material = dict(record); material.pop("review_fingerprint", None)

        if record.get("schema_version") != SCHEMA_VERSION:
            reasons.append("schema_version")
        if record.get("review_decision") not in ALLOWED_DECISIONS:
            reasons.append("invalid_review_decision")
        if not isinstance(expected, str) or len(expected) != 64:
            reasons.append("review_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("review_fingerprint_mismatch")

        if record.get("review_decision") == "approved":
            if record.get("ready_for_reviewed_promotion") is not True:
                reasons.append("approved_without_readiness")
            if record.get("readiness_reasons"):
                reasons.append("approved_with_readiness_reasons")
        if record.get("review_decision") == "rejected" and not record.get("reason_codes"):
            reasons.append("rejection_reason_required")

        for key in (
            "claims_pushed", "claims_merged", "claims_promoted",
            "push_authority", "merge_authority", "promotion_authority"
        ):
            if record.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return PromotionReviewVerification(not reasons, tuple(reasons))

    @staticmethod
    def learning_event(record):
        verification = SealedPromotionReview.verify(record)
        if not verification.ok:
            raise PromotionReviewError("unverified_review_for_learning")
        return {
            "event_type": "promotion_review",
            "outcome": record["review_decision"],
            "failed_checks": list(record["reason_codes"]) if record["review_decision"] == "rejected" else [],
            "request_fingerprint": record["request_fingerprint"],
            "result_fingerprint": record["result_fingerprint"],
            "review_fingerprint": record["review_fingerprint"],
            "advisory_only": True,
        }

    @staticmethod
    def write(record, path):
        verification = SealedPromotionReview.verify(record)
        if not verification.ok:
            raise PromotionReviewError(
                "invalid_promotion_review:" + ",".join(verification.reasons)
            )
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
        return path
