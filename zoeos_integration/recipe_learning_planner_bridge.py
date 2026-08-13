from __future__ import annotations

from dataclasses import dataclass,asdict
import re

from .provenance_promotion_learning import (
    ProvenancePromotionLearningLedger,
    ProvenancePromotionLearningError,
)

@dataclass(frozen=True)
class RecipeLearningPlannerState:
    learning_status:str
    record_count:int
    recipe_signal_count:int
    global_signal_count:int
    learning_error:str|None=None

    def to_dict(self):
        return asdict(self)

class RecipePromotionLearningPlannerBridge:
    """
    Compose verified v0.53 promotion-learning signals with an existing advisory
    planner result without weakening the planner's existing non-static priority.

    Rules:
    - existing non-static recommendation always stays recommended;
    - recipe-specific learning may replace only a static fallback;
    - recipe-specific signals outrank generic promotion-learning signals;
    - all learned proposals are non-executable and advisory-only;
    - corrupt learning data is surfaced and ignored.
    """

    def __init__(self,base_planner,learning_ledger,min_count=2):
        if not isinstance(learning_ledger,ProvenancePromotionLearningLedger):
            raise TypeError("provenance_promotion_learning_ledger_required")
        self.base_planner=base_planner
        self.learning_ledger=learning_ledger
        self.min_count=max(2,int(min_count))

    @staticmethod
    def _safe(value):
        return re.sub(r"[^a-z0-9]+","_",str(value).lower()).strip("_")[:72] or "unknown"

    @classmethod
    def _proposal_for_recipe_signal(cls,signal):
        recipe=str(signal["recipe_fingerprint"])
        key=str(signal["key"])
        count=int(signal["count"])
        return {
            "proposal_id":f"harden_recipe_{recipe[:12]}_{cls._safe(key)}",
            "title":f"Harden recipe-specific promotion blocker: {key}",
            "reason":(
                f"{key} blocked {count} verified promotion attempt(s) "
                f"for recipe {recipe[:12]}."
            ),
            "risk":"low",
            "success_condition":(
                "A deterministic regression or promoter check prevents or "
                "explicitly recovers from this blocker for the same recipe."
            ),
            "required_inputs":[],
            "blocked_by":[],
            "score":min(99,94+count),
            "executable":False,
            "advisory_only":True,
            "source":"verified_recipe_promotion_learning",
            "recipe_fingerprint":recipe,
            "failure_key":key,
        }

    @classmethod
    def _proposal_for_global_signal(cls,signal):
        key=str(signal["key"])
        count=int(signal["count"])
        return {
            "proposal_id":f"harden_promotion_{cls._safe(key)}",
            "title":f"Harden recurring promotion blocker: {key}",
            "reason":f"{key} blocked {count} verified promotion attempt(s).",
            "risk":"low",
            "success_condition":(
                "A deterministic regression or promoter check prevents or "
                "explicitly recovers from the recurring blocker."
            ),
            "required_inputs":[],
            "blocked_by":[],
            "score":min(93,86+count),
            "executable":False,
            "advisory_only":True,
            "source":"verified_promotion_learning",
            "failure_key":key,
        }

    def _learning(self):
        verification=self.learning_ledger.verify_integrity()
        if not verification.ok:
            return (
                RecipeLearningPlannerState(
                    "corrupt",
                    verification.record_count,
                    0,
                    0,
                    f"{verification.reason}:line={verification.bad_line}",
                ),
                [],
            )

        try:
            signals=self.learning_ledger.learning_signals(min_count=self.min_count)
        except ProvenancePromotionLearningError as exc:
            return (
                RecipeLearningPlannerState(
                    "corrupt",
                    verification.record_count,
                    0,
                    0,
                    str(exc),
                ),
                [],
            )

        recipe_signals=[
            s for s in signals
            if s.get("kind")=="recurring_recipe_promotion_blocker"
        ]
        global_signals=[
            s for s in signals
            if s.get("kind")=="recurring_promotion_blocker"
        ]

        proposals=[
            self._proposal_for_recipe_signal(s)
            for s in recipe_signals
        ]

        recipe_keys={str(s.get("key")) for s in recipe_signals}
        proposals.extend(
            self._proposal_for_global_signal(s)
            for s in global_signals
            if str(s.get("key")) not in recipe_keys
        )

        state=RecipeLearningPlannerState(
            "verified",
            verification.record_count,
            len(recipe_signals),
            len(global_signals),
            None,
        )
        return state,proposals

    @staticmethod
    def _sort(proposals):
        source_rank={
            "verified_recipe_promotion_learning":2,
            "verified_promotion_learning":1,
            "static":0,
        }
        return sorted(
            (dict(x) for x in proposals),
            key=lambda item:(
                -int(item.get("score") or 0),
                -source_rank.get(str(item.get("source") or ""),0),
                str(item.get("proposal_id") or ""),
            ),
        )

    def propose(self):
        base=dict(self.base_planner.propose() or {})
        state=dict(base.get("state") or {})
        recommended=dict(base.get("recommended") or {})
        alternatives=[dict(x) for x in (base.get("alternatives") or [])]

        learning_state,learned=self._learning()
        state.update({
            "recipe_promotion_learning_status":learning_state.learning_status,
            "recipe_promotion_learning_record_count":learning_state.record_count,
            "recipe_promotion_learning_recipe_signal_count":learning_state.recipe_signal_count,
            "recipe_promotion_learning_global_signal_count":learning_state.global_signal_count,
            "recipe_promotion_learning_error":learning_state.learning_error,
        })

        if str(recommended.get("source") or "static")!="static":
            alternatives.extend(learned)
            return {
                "state":state,
                "recommended":recommended,
                "alternatives":self._sort(alternatives),
            }

        if not learned:
            return {
                "state":state,
                "recommended":recommended,
                "alternatives":self._sort(alternatives),
            }

        candidates=self._sort([recommended,*alternatives,*learned])
        return {
            "state":state,
            "recommended":candidates[0],
            "alternatives":candidates[1:],
        }
