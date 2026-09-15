from __future__ import annotations

from .outcome_promotion_result import OutcomePromotionResultRecorder
from .promotion_outcome_learning_ledger import PromotionOutcomeLearningLedger

class PromotionResultLearningBridgeError(ValueError):
    pass

class PromotionResultLearningBridge:
    """
    Convert only a verified v0.77 factual promotion result into the
    privacy-minimised learned_promotion_outcome event accepted by the existing
    tamper-evident PromotionOutcomeLearningLedger.

    This bridge does not execute promotion actions and does not write anywhere
    except through the supplied verified learning ledger.
    """

    @staticmethod
    def event_from_result(result):
        result = dict(result or {})
        verification = OutcomePromotionResultRecorder.verify(result)
        if not verification.ok:
            raise PromotionResultLearningBridgeError(
                "unverified_promotion_result:" + "|".join(verification.reasons)
            )

        failed = [
            str(item.get("check_id") or "")
            for item in (result.get("check_results") or [])
            if item.get("status") != "passed"
        ]

        if result.get("observed_ref_after") != result.get("expected_head_commit"):
            failed.append("promotion_ref_mismatch")
        if result.get("artifact_observed") is not True:
            failed.append("promotion_artifact_not_observed")
        if result.get("release_observed") is not True:
            failed.append("promotion_release_not_observed")

        failed = sorted(dict.fromkeys(x for x in failed if x))

        if result.get("promotion_status") == "succeeded" and failed:
            raise PromotionResultLearningBridgeError(
                "successful_result_contains_failure_signal"
            )

        return {
            "event_type": "learned_promotion_outcome",
            "outcome": result["promotion_status"],
            "failed_checks": failed,
            "packet_fingerprint": result["packet_fingerprint"],
            "learned_recipe_fingerprint":
                result["learned_recipe_fingerprint"],
            "outcome_fingerprint": result["outcome_fingerprint"],
            "advisory_only": True,
        }

    @classmethod
    def append_verified_result(cls, result, ledger):
        if not isinstance(ledger, PromotionOutcomeLearningLedger):
            raise TypeError("promotion_outcome_learning_ledger_required")

        event = cls.event_from_result(result)
        record = ledger.append_event(event)
        return {
            "event": event,
            "ledger_record": record,
            "execution_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
