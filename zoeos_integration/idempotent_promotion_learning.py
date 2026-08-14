from __future__ import annotations

from dataclasses import dataclass,asdict

from .promotion_outcome_learning_ledger import (
    PromotionOutcomeLearningLedger,
    PromotionOutcomeLearningError,
)
from .promotion_result_learning_bridge import PromotionResultLearningBridge

class IdempotentPromotionLearningError(ValueError):
    pass

@dataclass(frozen=True)
class PromotionLearningIngestResult:
    appended:bool
    duplicate:bool
    sequence:int
    record_hash:str
    outcome_fingerprint:str
    learned_recipe_fingerprint:str
    execution_authority:bool=False
    push_authority:bool=False
    merge_authority:bool=False
    promotion_authority:bool=False
    def to_dict(self):
        return asdict(self)

class IdempotentPromotionResultLearning:
    """
    Prevent the same verified promotion outcome from being counted more than once.

    The v0.65 ledger remains authoritative. This adapter verifies the chain,
    checks outcome_fingerprint uniqueness, and only then appends through the
    existing ledger API. Replaying the same factual result returns the original
    record rather than incrementing recurrence counts.
    """

    def __init__(self,ledger):
        if not isinstance(ledger,PromotionOutcomeLearningLedger):
            raise TypeError("promotion_outcome_learning_ledger_required")
        self.ledger=ledger

    def ingest_event(self,event):
        event=dict(event or {})
        verification=self.ledger.verify_integrity()
        if not verification.ok:
            raise PromotionOutcomeLearningError(
                f"promotion_outcome_learning_corrupt:"
                f"line={verification.bad_line}:reason={verification.reason}"
            )

        (
            outcome,
            failed,
            packet_fp,
            recipe_fp,
            outcome_fp,
        )=self.ledger._validated_event(event)

        matches=[
            record
            for record in self.ledger.read()
            if record.get("outcome_fingerprint")==outcome_fp
        ]

        if len(matches)>1:
            raise IdempotentPromotionLearningError(
                "duplicate_outcome_fingerprint_already_in_ledger"
            )

        if matches:
            existing=matches[0]
            if (
                existing.get("outcome")!=outcome
                or list(existing.get("failed_checks") or [])!=failed
                or existing.get("packet_fingerprint")!=packet_fp
                or existing.get("learned_recipe_fingerprint")!=recipe_fp
            ):
                raise IdempotentPromotionLearningError(
                    "outcome_fingerprint_identity_conflict"
                )
            return PromotionLearningIngestResult(
                appended=False,
                duplicate=True,
                sequence=int(existing["sequence"]),
                record_hash=str(existing["record_hash"]),
                outcome_fingerprint=outcome_fp,
                learned_recipe_fingerprint=recipe_fp,
            )

        record=self.ledger.append_event(event)
        return PromotionLearningIngestResult(
            appended=True,
            duplicate=False,
            sequence=int(record["sequence"]),
            record_hash=str(record["record_hash"]),
            outcome_fingerprint=outcome_fp,
            learned_recipe_fingerprint=recipe_fp,
        )

    def ingest_verified_result(self,result):
        event=PromotionResultLearningBridge.event_from_result(result)
        return self.ingest_event(event)
