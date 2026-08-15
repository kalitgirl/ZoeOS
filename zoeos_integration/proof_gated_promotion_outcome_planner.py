from __future__ import annotations

from .distinct_recurrence_proof import DistinctRecurrenceProof

class ProofGatedPromotionPlannerError(ValueError):
    pass

class ProofGatedPromotionOutcomePlanner:
    """
    Require a sealed v0.93 distinct-recurrence proof before a learned
    recipe-specific promotion blocker may remain the planner recommendation.

    Existing non-learning recommendations remain authoritative. The wrapper
    does not execute, stage, push, merge, release, or promote.
    """

    LEARNED_SOURCE = "verified_deduped_promotion_outcome_learning"

    def __init__(self, planner, proofs_by_recipe):
        self.planner = planner
        self.proofs_by_recipe = dict(proofs_by_recipe or {})

    @staticmethod
    def _candidate_score(candidate):
        return int(dict(candidate or {}).get("score") or 0)

    @classmethod
    def _is_learned(cls, candidate):
        return str(dict(candidate or {}).get("source") or "") == cls.LEARNED_SOURCE

    @staticmethod
    def _non_learning_fallback(result):
        candidates = [
            dict(x)
            for x in (
                [result.get("recommended")]
                + list(result.get("alternatives") or [])
            )
            if x and not ProofGatedPromotionOutcomePlanner._is_learned(x)
        ]
        if not candidates:
            raise ProofGatedPromotionPlannerError(
                "non_learning_fallback_required"
            )
        candidates.sort(
            key=lambda p: (
                -int(p.get("score") or 0),
                str(p.get("proposal_id") or ""),
            )
        )
        return candidates[0]

    def _verify_matching_proof(self, proposal):
        if proposal.get("learning_scope") != "learned_recipe":
            return None, ("recipe_specific_recurrence_proof_required",)

        recipe_fp = str(
            proposal.get("learned_recipe_fingerprint") or ""
        )
        if len(recipe_fp) != 64:
            return None, ("learned_recipe_fingerprint_required",)

        proof = dict(self.proofs_by_recipe.get(recipe_fp) or {})
        if not proof:
            return None, ("distinct_recurrence_proof_required",)

        verification = DistinctRecurrenceProof.verify(proof)
        if not verification.ok:
            return proof, tuple(
                "distinct_recurrence_proof_" + reason
                for reason in verification.reasons
            )

        if str(proof.get("learned_recipe_fingerprint") or "") != recipe_fp:
            return proof, ("distinct_recurrence_proof_recipe_mismatch",)

        if proof.get("dedupe_contract") != "outcome_fingerprint":
            return proof, ("distinct_recurrence_proof_dedupe_contract_required",)

        if proof.get("replayed_reports_count_as_new_evidence") is not False:
            return proof, ("distinct_recurrence_proof_replay_policy_invalid",)

        return proof, ()

    def propose(self):
        result = dict(self.planner.propose() or {})
        state = dict(result.get("state") or {})
        recommended = dict(result.get("recommended") or {})
        alternatives = [
            dict(x) for x in (result.get("alternatives") or [])
        ]

        state.update({
            "distinct_recurrence_proof_gate": "not_applicable",
            "proof_gate_execution_authority": False,
            "proof_gate_staging_authority": False,
            "proof_gate_push_authority": False,
            "proof_gate_merge_authority": False,
            "proof_gate_promotion_authority": False,
        })

        if not self._is_learned(recommended):
            return {
                "state": state,
                "recommended": recommended,
                "alternatives": alternatives,
            }

        proof, reasons = self._verify_matching_proof(recommended)

        if reasons:
            blocked = dict(recommended)
            blocked["blocked_by"] = sorted(dict.fromkeys(
                list(blocked.get("blocked_by") or []) + list(reasons)
            ))
            blocked["distinct_recurrence_proof_verified"] = False

            fallback = self._non_learning_fallback(result)
            remaining = [
                dict(x)
                for x in alternatives
                if str(x.get("proposal_id") or "")
                != str(fallback.get("proposal_id") or "")
            ]
            remaining.append(blocked)

            state.update({
                "distinct_recurrence_proof_gate": "blocked",
                "distinct_recurrence_proof_gate_reasons":
                    list(reasons),
            })
            return {
                "state": state,
                "recommended": fallback,
                "alternatives": remaining,
            }

        gated = dict(recommended)
        gated.update({
            "distinct_recurrence_proof_verified": True,
            "distinct_recurrence_proof_fingerprint":
                proof["proof_fingerprint"],
            "distinct_recurrence_unique_outcome_count":
                int(proof["unique_outcome_count"]),
            "distinct_recurrence_provenance_fingerprint":
                proof["distinct_recurrence_provenance_fingerprint"],
        })

        # Preserve downstream compatibility: do not rewrite the source marker.
        gated["source"] = self.LEARNED_SOURCE
        gated["executable"] = False
        gated["advisory_only"] = True

        state.update({
            "distinct_recurrence_proof_gate": "verified",
            "distinct_recurrence_proof_fingerprint":
                proof["proof_fingerprint"],
            "distinct_recurrence_unique_outcome_count":
                int(proof["unique_outcome_count"]),
        })

        return {
            "state": state,
            "recommended": gated,
            "alternatives": alternatives,
        }
