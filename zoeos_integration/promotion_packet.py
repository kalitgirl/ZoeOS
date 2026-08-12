from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import re

SCHEMA_VERSION = 1
ALLOWED_REVIEW_DECISIONS = frozenset({"approved", "rejected"})

class PromotionPacketError(ValueError):
    pass

@dataclass(frozen=True)
class PromotionPacketVerification:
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

class SealedPromotionPacket:
    """
    Build a deterministic, non-executable release handoff from an approved,
    SHA-256 sealed v0.35 promotion-review record.

    A packet is evidence for a separate trusted promoter. It cannot push,
    merge, update refs, publish releases, or claim any of those actions occurred.
    """

    @staticmethod
    def _verify_review(review):
        review = dict(review or {})
        reasons = []

        expected = review.get("review_fingerprint")
        material = dict(review)
        material.pop("review_fingerprint", None)

        if review.get("schema_version") != 1:
            reasons.append("review_schema_version")
        if review.get("review_decision") not in ALLOWED_REVIEW_DECISIONS:
            reasons.append("invalid_review_decision")
        if not isinstance(expected, str) or len(expected) != 64:
            reasons.append("review_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("review_fingerprint_mismatch")

        if review.get("review_decision") == "approved":
            if review.get("ready_for_reviewed_promotion") is not True:
                reasons.append("approved_without_readiness")
            if review.get("readiness_reasons"):
                reasons.append("approved_with_readiness_reasons")

        if review.get("review_decision") == "rejected" and not review.get("reason_codes"):
            reasons.append("rejection_reason_required")

        for key in (
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if review.get(key) is not False:
                reasons.append("review_" + key + "_must_be_false")

        return tuple(reasons)

    @staticmethod
    def _safe_version(value):
        version = str(value or "").strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", version):
            raise PromotionPacketError("invalid_target_version")
        return version

    @staticmethod
    def _safe_branch(value):
        branch = str(value or "").strip()
        if (
            not branch
            or branch.startswith(".")
            or ".." in branch
            or not re.fullmatch(r"[A-Za-z0-9._/-]+", branch)
        ):
            raise PromotionPacketError("invalid_target_branch")
        return branch[:160]

    def build(
        self,
        review_record,
        *,
        current_baseline_commit,
        target_version,
    ):
        review = dict(review_record or {})
        reasons = list(self._verify_review(review))

        if review.get("review_decision") != "approved":
            reasons.append("approved_review_required")

        baseline = str(review.get("baseline_commit") or "")
        current_baseline = str(current_baseline_commit or "")
        if not current_baseline:
            reasons.append("current_baseline_commit_required")
        elif baseline != current_baseline:
            reasons.append("baseline_commit_mismatch")

        for key in ("request_fingerprint", "result_fingerprint", "review_fingerprint"):
            value = review.get(key)
            if not isinstance(value, str) or len(value) != 64:
                reasons.append(key + "_required")

        required_tests = tuple(sorted(dict.fromkeys(
            str(x) for x in (review.get("required_test_ids") or [])
        )))
        if not required_tests:
            reasons.append("required_test_ids_missing")

        version = self._safe_version(target_version)
        branch = self._safe_branch(review.get("target_branch"))

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise PromotionPacketError("|".join(reasons))

        packet = {
            "schema_version": SCHEMA_VERSION,
            "component_version": "0.36.0",
            "target_version": version,
            "baseline_commit": baseline,
            "target_branch": branch,
            "request_fingerprint": review["request_fingerprint"],
            "result_fingerprint": review["result_fingerprint"],
            "review_fingerprint": review["review_fingerprint"],
            "reviewer_id": str(review.get("reviewer_id") or ""),
            "required_test_ids": list(required_tests),
            "approved_for_trusted_promotion_review": True,
            "required_trusted_promoter_checks": [
                "baseline_still_matches",
                "review_fingerprint_still_verifies",
                "validation_result_still_matches_review",
                "all_required_tests_remain_passed",
                "no_undeclared_files_in_promotion_diff",
            ],
            "forbidden_operations": [
                "force_push",
                "merge_unvalidated_head",
                "publish_unverified_artifact",
                "claim_merge_before_ref_change",
                "claim_promotion_before_release_exists",
            ],
            "execution_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
        }
        packet["packet_fingerprint"] = _sha256(_canonical(packet))
        return packet

    @staticmethod
    def verify(packet):
        packet = dict(packet or {})
        reasons = []

        expected = packet.get("packet_fingerprint")
        material = dict(packet)
        material.pop("packet_fingerprint", None)

        if packet.get("schema_version") != SCHEMA_VERSION:
            reasons.append("schema_version")
        if not isinstance(expected, str) or len(expected) != 64:
            reasons.append("packet_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("packet_fingerprint_mismatch")

        if packet.get("approved_for_trusted_promotion_review") is not True:
            reasons.append("approved_review_flag_required")
        if not packet.get("required_test_ids"):
            reasons.append("required_test_ids_missing")

        required_checks = {
            "baseline_still_matches",
            "review_fingerprint_still_verifies",
            "validation_result_still_matches_review",
            "all_required_tests_remain_passed",
            "no_undeclared_files_in_promotion_diff",
        }
        if not required_checks.issubset(
            set(packet.get("required_trusted_promoter_checks") or [])
        ):
            reasons.append("trusted_promoter_checks_incomplete")

        for key in (
            "execution_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
        ):
            if packet.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return PromotionPacketVerification(not reasons, tuple(reasons))

    @staticmethod
    def write(packet, path):
        verification = SealedPromotionPacket.verify(packet)
        if not verification.ok:
            raise PromotionPacketError(
                "invalid_promotion_packet:" + ",".join(verification.reasons)
            )
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(
            json.dumps(packet, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(path)
        return path

    @staticmethod
    def learning_event_from_error(error):
        """
        Privacy-minimised advisory signal. Does not include review text, file
        contents, or reviewer free-form notes.
        """
        reasons = tuple(
            sorted(dict.fromkeys(
                part.split(":", 1)[0]
                for part in str(error or "").split("|")
                if part
            ))
        )
        return {
            "event_type": "promotion_packet_blocked",
            "failed_checks": list(reasons),
            "advisory_only": True,
        }
