from __future__ import annotations

from .deduped_outcome_recipe_binder import (
    BoundDedupedOutcomeRecipePlanner,
    ReviewedDedupedOutcomeRecipeBindingRegistry,
)

class ProofBoundRecipeBindingError(ValueError):
    pass

class ProofBoundDedupedOutcomeRecipePlanner:
    """
    Bind only learned recommendations that already passed the v0.94
    distinct-recurrence proof gate, then preserve the exact proof identity
    through the existing reviewed recipe-binding handoff.

    This wrapper is metadata-only and grants no execution authority.
    """

    def __init__(self, planner, binding_registry, sealed_recipe_registry):
        if not isinstance(
            binding_registry,
            ReviewedDedupedOutcomeRecipeBindingRegistry,
        ):
            raise TypeError(
                "reviewed_deduped_outcome_recipe_binding_registry_required"
            )
        self.planner = planner
        self.binding_registry = binding_registry
        self.sealed_recipe_registry = sealed_recipe_registry

    @staticmethod
    def _validate_proof_gated_proposal(proposal):
        proposal = dict(proposal or {})
        reasons = []

        if (
            proposal.get("source")
            != "verified_deduped_promotion_outcome_learning"
            or proposal.get("learning_scope") != "learned_recipe"
        ):
            return tuple(reasons)

        if proposal.get("distinct_recurrence_proof_verified") is not True:
            reasons.append("distinct_recurrence_proof_verified_required")

        for key in (
            "distinct_recurrence_proof_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(proposal.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if int(
            proposal.get("distinct_recurrence_unique_outcome_count") or 0
        ) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        if proposal.get("dedupe_contract") != "outcome_fingerprint":
            reasons.append("dedupe_contract_required")
        if proposal.get("executable") is True:
            reasons.append("learned_proposal_must_be_advisory")
        if proposal.get("advisory_only") is not True:
            reasons.append("learned_proposal_advisory_marker_required")

        return tuple(dict.fromkeys(reasons))

    def propose(self):
        upstream = dict(self.planner.propose() or {})
        proposal = dict(upstream.get("recommended") or {})

        # Preserve non-learning behavior exactly.
        if (
            proposal.get("source")
            != "verified_deduped_promotion_outcome_learning"
            or proposal.get("learning_scope") != "learned_recipe"
        ):
            return upstream

        reasons = self._validate_proof_gated_proposal(proposal)
        if reasons:
            raise ProofBoundRecipeBindingError("|".join(reasons))

        proof_fingerprint = proposal[
            "distinct_recurrence_proof_fingerprint"
        ]
        provenance_fingerprint = proposal[
            "distinct_recurrence_provenance_fingerprint"
        ]
        unique_count = int(
            proposal["distinct_recurrence_unique_outcome_count"]
        )

        # Delegate the actual reviewed binding rules to the existing binder.
        bound = BoundDedupedOutcomeRecipePlanner(
            self.planner,
            self.binding_registry,
            self.sealed_recipe_registry,
        ).propose()

        adapted = dict(bound.get("recommended") or {})
        state = dict(bound.get("state") or {})

        if (
            adapted.get("reviewed_deduped_outcome_binding_applied")
            is not True
        ):
            raise ProofBoundRecipeBindingError(
                "reviewed_binding_not_applied"
            )

        # Preserve proof identity through the handoff.
        adapted.update({
            "distinct_recurrence_proof_bound_to_reviewed_recipe": True,
            "distinct_recurrence_proof_fingerprint":
                proof_fingerprint,
            "distinct_recurrence_provenance_fingerprint":
                provenance_fingerprint,
            "distinct_recurrence_unique_outcome_count":
                unique_count,
            "proof_bound_reviewed_recipe_binding": True,
            "executable": False,
            "advisory_only": True,
        })

        state.update({
            "proof_bound_reviewed_recipe_binding": True,
            "proof_bound_distinct_recurrence_proof_fingerprint":
                proof_fingerprint,
            "proof_bound_distinct_recurrence_provenance_fingerprint":
                provenance_fingerprint,
            "proof_bound_distinct_recurrence_unique_outcome_count":
                unique_count,
            "proof_bound_execution_authority": False,
            "proof_bound_staging_authority": False,
            "proof_bound_push_authority": False,
            "proof_bound_merge_authority": False,
            "proof_bound_promotion_authority": False,
        })

        return {
            "state": state,
            "recommended": adapted,
            "alternatives": [
                dict(x)
                for x in (bound.get("alternatives") or [])
            ],
        }
