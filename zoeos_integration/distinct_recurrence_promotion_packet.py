from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import re

from .distinct_recurrence_promotion_review import (
    DistinctRecurrencePromotionReviewRecorder,
)

class DistinctRecurrencePromotionPacketError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class DistinctRecurrencePromotionPacket:
    """
    Seal an approved v0.89 distinct-recurrence review into a non-executable
    promotion handoff packet.

    This component performs no push, merge, release, or promotion.
    """

    REQUIRED_TRUSTED_PROMOTER_CHECKS = (
        "baseline_still_matches",
        "review_fingerprint_still_verifies",
        "request_validation_lineage_still_matches",
        "distinct_recurrence_provenance_still_matches",
        "minimum_distinct_recurrence_still_holds",
        "all_required_tests_remain_passed",
        "no_undeclared_files_in_promotion_diff",
    )

    @staticmethod
    def verify_review(review):
        row = dict(review or {})
        verification = DistinctRecurrencePromotionReviewRecorder.verify(row)
        reasons = list(verification.reasons)

        if row.get("review_decision") != "approved":
            reasons.append("approved_review_required")
        if row.get("ready_for_reviewed_promotion") is not True:
            reasons.append("clean_readiness_required")
        if row.get("readiness_reasons"):
            reasons.append("readiness_reasons_must_be_empty")
        if int(row.get("distinct_outcome_count") or 0) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        review,
        *,
        baseline_commit,
        target_version,
        component_version,
    ):
        review = dict(review or {})
        reasons = list(self.verify_review(review))

        baseline = str(baseline_commit or "").strip()
        target = str(target_version or "").strip()
        component = str(component_version or "").strip()

        if not baseline:
            reasons.append("baseline_commit_required")
        if not re.fullmatch(
            r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?",
            target,
        ):
            reasons.append("invalid_target_version")
        if not component:
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise DistinctRecurrencePromotionPacketError(
                "|".join(reasons)
            )

        packet = {
            "schema_version": 1,
            "component_version": component,
            "target_version": target,
            "baseline_commit": baseline,
            "review_fingerprint":
                review["review_fingerprint"],
            "request_fingerprint":
                review["request_fingerprint"],
            "validation_result_fingerprint":
                review["validation_result_fingerprint"],
            "distinct_recurrence_provenance_bound": True,
            "distinct_recurrence_provenance_fingerprint":
                review[
                    "distinct_recurrence_provenance_fingerprint"
                ],
            "learned_recipe_fingerprint":
                review["learned_recipe_fingerprint"],
            "distinct_outcome_count":
                int(review["distinct_outcome_count"]),
            "required_trusted_promoter_checks":
                list(self.REQUIRED_TRUSTED_PROMOTER_CHECKS),
            "execution_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
        }
        packet["packet_fingerprint"] = _sha256(
            _canonical(packet)
        )
        return packet

    @staticmethod
    def verify(packet):
        row = dict(packet or {})
        reasons = []

        expected = str(row.get("packet_fingerprint") or "")
        material = dict(row)
        material.pop("packet_fingerprint", None)

        if row.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(expected) != 64:
            reasons.append("packet_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("packet_fingerprint_mismatch")

        if row.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append(
                "distinct_recurrence_provenance_bound_required"
            )

        for key in (
            "review_fingerprint",
            "request_fingerprint",
            "validation_result_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(row.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if int(row.get("distinct_outcome_count") or 0) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        checks = tuple(
            row.get("required_trusted_promoter_checks") or []
        )
        if checks != (
            DistinctRecurrencePromotionPacket
            .REQUIRED_TRUSTED_PROMOTER_CHECKS
        ):
            reasons.append(
                "trusted_promoter_check_contract_mismatch"
            )

        for key in (
            "execution_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
        ):
            if row.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
