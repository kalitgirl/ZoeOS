from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class DistinctRecurrencePromotionReviewError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class DistinctRecurrencePromotionReviewRecorder:
    """
    Seal a trusted review decision for a v0.88 distinct-recurrence
    promotion-readiness decision.

    This recorder never pushes, merges, releases, or promotes.
    """

    @staticmethod
    def _verify_readiness(readiness):
        r = dict(
            readiness.to_dict()
            if hasattr(readiness, "to_dict")
            else readiness or {}
        )
        reasons = []

        if r.get("ready_for_reviewed_promotion") is not True:
            reasons.append("clean_readiness_required")
        if tuple(r.get("reasons") or ()):
            reasons.append("readiness_reasons_must_be_empty")

        for key in (
            "request_fingerprint",
            "validation_result_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(r.get(key) or "")) != 64:
                reasons.append("readiness_" + key + "_required")

        if int(r.get("distinct_outcome_count") or 0) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        for key in ("merge_authority", "promotion_authority"):
            if r.get(key) is not False:
                reasons.append("readiness_" + key + "_must_be_false")

        return r, tuple(dict.fromkeys(reasons))

    def build(
        self,
        readiness,
        *,
        reviewer_id,
        decision,
        reason_codes=(),
        component_version,
    ):
        r, reasons = self._verify_readiness(readiness)
        reasons = list(reasons)

        reviewer = str(reviewer_id or "").strip()
        review_decision = str(decision or "").strip().lower()
        codes = tuple(sorted(dict.fromkeys(
            str(x).strip()
            for x in reason_codes
            if str(x).strip()
        )))

        if not reviewer:
            reasons.append("reviewer_id_required")
        if review_decision not in {"approved", "rejected"}:
            reasons.append("invalid_review_decision")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        if review_decision == "rejected" and not codes:
            reasons.append("rejection_reason_required")

        if review_decision == "approved":
            if r.get("ready_for_reviewed_promotion") is not True:
                reasons.append("cannot_approve_blocked_readiness")
            if tuple(r.get("reasons") or ()):
                reasons.append("cannot_approve_with_readiness_reasons")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise DistinctRecurrencePromotionReviewError(
                "|".join(reasons)
            )

        record = {
            "schema_version": 1,
            "component_version": str(component_version),
            "reviewer_id": reviewer,
            "review_decision": review_decision,
            "reason_codes": list(codes),
            "ready_for_reviewed_promotion": True,
            "readiness_reasons": [],
            "request_fingerprint": r["request_fingerprint"],
            "validation_result_fingerprint":
                r["validation_result_fingerprint"],
            "distinct_recurrence_provenance_bound": True,
            "distinct_recurrence_provenance_fingerprint":
                r["distinct_recurrence_provenance_fingerprint"],
            "learned_recipe_fingerprint":
                r["learned_recipe_fingerprint"],
            "distinct_outcome_count":
                int(r["distinct_outcome_count"]),
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        record["review_fingerprint"] = _sha(_canonical(record))
        return record

    @staticmethod
    def verify(record):
        r = dict(record or {})
        reasons = []

        expected = str(r.get("review_fingerprint") or "")
        material = dict(r)
        material.pop("review_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if r.get("review_decision") not in {"approved", "rejected"}:
            reasons.append("invalid_review_decision")
        if len(expected) != 64:
            reasons.append("review_fingerprint_missing")
        elif _sha(_canonical(material)) != expected:
            reasons.append("review_fingerprint_mismatch")

        if r.get("review_decision") == "approved":
            if r.get("ready_for_reviewed_promotion") is not True:
                reasons.append("approved_without_readiness")
            if r.get("readiness_reasons"):
                reasons.append("approved_with_readiness_reasons")

        if r.get("review_decision") == "rejected" and not r.get("reason_codes"):
            reasons.append("rejection_reason_required")

        if r.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append(
                "distinct_recurrence_provenance_bound_required"
            )

        for key in (
            "request_fingerprint",
            "validation_result_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(r.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if int(r.get("distinct_outcome_count") or 0) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        for key in (
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )

    @staticmethod
    def learning_event(record):
        verification = (
            DistinctRecurrencePromotionReviewRecorder.verify(record)
        )
        if not verification.ok:
            raise DistinctRecurrencePromotionReviewError(
                "unverified_review_for_learning"
            )

        return {
            "event_type":
                "distinct_recurrence_promotion_review",
            "outcome":
                record["review_decision"],
            "failed_checks":
                list(record["reason_codes"])
                if record["review_decision"] == "rejected"
                else [],
            "distinct_recurrence_provenance_fingerprint":
                record[
                    "distinct_recurrence_provenance_fingerprint"
                ],
            "learned_recipe_fingerprint":
                record["learned_recipe_fingerprint"],
            "distinct_outcome_count":
                record["distinct_outcome_count"],
            "review_fingerprint":
                record["review_fingerprint"],
            "advisory_only": True,
        }
