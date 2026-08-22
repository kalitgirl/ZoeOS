from __future__ import annotations

from .promotion_outcome_learning_ledger import PromotionOutcomeLearningLedger

class DedupedPromotionOutcomePlanner:
    """
    Planner adapter over the v0.79 idempotent outcome ledger.

    A recurring blocker can affect a static fallback only after multiple
    distinct outcome_fingerprints have actually been appended.
    """

    def __init__(self, base_planner, learning_ledger, min_count=2):
        if not isinstance(learning_ledger, PromotionOutcomeLearningLedger):
            raise TypeError("promotion_outcome_learning_ledger_required")
        self.base_planner = base_planner
        self.learning_ledger = learning_ledger
        self.min_count = max(2, int(min_count))

    def _learned(self):
        integrity = self.learning_ledger.verify_integrity()
        if not integrity.ok:
            return "corrupt", integrity.record_count, []

        signals = self.learning_ledger.learning_signals(
            min_count=self.min_count
        )
        recipe_signals = [
            s for s in signals
            if s.get("kind") ==
            "recurring_learned_recipe_promotion_blocker"
        ]
        recipe_keys = {str(s["key"]) for s in recipe_signals}

        proposals = []
        for signal in recipe_signals:
            proposals.append({
                "proposal_id":
                    "harden_deduped_recipe_"
                    + str(signal["learned_recipe_fingerprint"])[:12]
                    + "_"
                    + str(signal["key"]),
                "title":
                    "Harden genuinely recurring promotion blocker: "
                    + str(signal["key"]),
                "reason":
                    f"{signal['key']} occurred in {signal['count']} "
                    "distinct verified factual promotion outcomes for "
                    "this learned recipe.",
                "risk": "low",
                "success_condition":
                    "A deterministic regression or trusted-promoter "
                    "check handles this blocker before another attempt.",
                "required_inputs": [],
                "blocked_by": [],
                "score": min(99, 95 + int(signal["count"])),
                "source":
                    "verified_deduped_promotion_outcome_learning",
                "learning_scope": "learned_recipe",
                "learned_recipe_fingerprint":
                    signal["learned_recipe_fingerprint"],
                "failure_key": signal["key"],
                "dedupe_contract": "outcome_fingerprint",
                "executable": False,
                "advisory_only": True,
            })

        for signal in signals:
            if signal.get("kind") != "recurring_promotion_blocker":
                continue
            if str(signal["key"]) in recipe_keys:
                continue
            proposals.append({
                "proposal_id":
                    "harden_deduped_global_" + str(signal["key"]),
                "title":
                    "Harden genuinely recurring promotion blocker: "
                    + str(signal["key"]),
                "reason":
                    f"{signal['key']} occurred in {signal['count']} "
                    "distinct verified factual promotion outcomes.",
                "risk": "low",
                "success_condition":
                    "A deterministic regression or trusted-promoter "
                    "check handles this blocker before another attempt.",
                "required_inputs": [],
                "blocked_by": [],
                "score": min(94, 88 + int(signal["count"])),
                "source":
                    "verified_deduped_promotion_outcome_learning",
                "learning_scope": "global",
                "failure_key": signal["key"],
                "dedupe_contract": "outcome_fingerprint",
                "executable": False,
                "advisory_only": True,
            })

        proposals.sort(
            key=lambda p: (
                -int(p.get("score") or 0),
                str(p.get("proposal_id") or ""),
            )
        )
        return "verified", integrity.record_count, proposals

    def propose(self):
        base = dict(self.base_planner.propose() or {})
        state = dict(base.get("state") or {})
        recommended = dict(base.get("recommended") or {})
        alternatives = [dict(x) for x in (base.get("alternatives") or [])]

        status, record_count, learned = self._learned()
        state.update({
            "promotion_outcome_learning_status": status,
            "promotion_outcome_learning_record_count": record_count,
            "promotion_outcome_learning_dedupe_contract":
                "outcome_fingerprint",
        })

        if str(recommended.get("source") or "static") != "static":
            alternatives.extend(learned)
            return {
                "state": state,
                "recommended": recommended,
                "alternatives": alternatives,
            }

        if not learned:
            return {
                "state": state,
                "recommended": recommended,
                "alternatives": alternatives,
            }

        candidates = [recommended, *alternatives, *learned]
        candidates.sort(
            key=lambda p: (
                -int(p.get("score") or 0),
                str(p.get("proposal_id") or ""),
            )
        )
        return {
            "state": state,
            "recommended": candidates[0],
            "alternatives": candidates[1:],
        }
