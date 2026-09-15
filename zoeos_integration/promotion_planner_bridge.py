from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class PromotionPlannerBridgeState:
    promotion_history_status:str
    promotion_history_recommendation_count:int
    promotion_history_error:str|None=None
    def to_dict(self):
        return {
            "promotion_history_status":self.promotion_history_status,
            "promotion_history_recommendation_count":self.promotion_history_recommendation_count,
            "promotion_history_error":self.promotion_history_error,
        }

class PromotionAwareNextStepPlanner:
    """
    Compose v0.39 PromotionHistoryAdvisor with the existing NextStepPlanner.
    Existing non-static base recommendations always remain authoritative.
    """

    def __init__(self,base_planner,promotion_advisor):
        self.base_planner=base_planner
        self.promotion_advisor=promotion_advisor

    @staticmethod
    def _normalize(item):
        item=dict(item or {})
        item["executable"]=False
        item["advisory_only"]=True
        return item

    def _promotion(self):
        verification=self.promotion_advisor.verify_integrity()
        if not verification.ok:
            return PromotionPlannerBridgeState(
                "corrupt",0,f"{verification.reason}:line={verification.bad_line}"
            ),[]
        try:
            recommendations=[self._normalize(x) for x in self.promotion_advisor.recommend()]
        except Exception as exc:
            return PromotionPlannerBridgeState(
                "corrupt",0,f"{exc.__class__.__name__}:{exc}"
            ),[]
        return PromotionPlannerBridgeState("verified",len(recommendations),None),recommendations

    @staticmethod
    def _sort(proposals):
        return sorted(
            (dict(x) for x in proposals),
            key=lambda x:(
                -int(x.get("score") or 0),
                -(1 if x.get("source")=="verified_promotion_history" else 0),
                str(x.get("proposal_id") or ""),
            ),
        )

    def propose(self):
        base=dict(self.base_planner.propose() or {})
        state=dict(base.get("state") or {})
        recommended=dict(base.get("recommended") or {})
        alternatives=[dict(x) for x in (base.get("alternatives") or [])]

        promotion_state,promotion=self._promotion()
        state.update(promotion_state.to_dict())

        if str(recommended.get("source") or "static")!="static":
            alternatives.extend(promotion)
            return {
                "state":state,
                "recommended":recommended,
                "alternatives":self._sort(alternatives),
            }

        if not promotion:
            return {
                "state":state,
                "recommended":recommended,
                "alternatives":self._sort(alternatives),
            }

        candidates=self._sort([recommended,*alternatives,*promotion])
        return {
            "state":state,
            "recommended":candidates[0],
            "alternatives":candidates[1:],
        }
