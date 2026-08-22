from __future__ import annotations

from .proof_bound_deduped_outcome_recipe_binder import ProofBoundDedupedOutcomeRecipePlanner
from .deduped_outcome_recipe_binder import ReviewedDedupedOutcomeRecipeBindingRegistry
from .sealed_recipe_bridge import SealedCatalogPlannerPreflightBridge,VerifiedSealedRecipeRegistry

class ProofBoundRecipePreflightError(ValueError): pass

class ProofBoundSealedRecipePreflightBridge:
    """Require the v0.95 proof-bound reviewed binding before sealed preflight.

    The exact recurrence proof fingerprint, provenance fingerprint and unique
    factual-outcome count are carried into the preflight handoff. The existing
    sealed recipe remains authoritative for file scope and required tests.
    """
    def __init__(self,planner,binding_registry,sealed_recipe_registry,preflight):
        if not isinstance(binding_registry,ReviewedDedupedOutcomeRecipeBindingRegistry):
            raise TypeError("reviewed_deduped_outcome_recipe_binding_registry_required")
        if not isinstance(sealed_recipe_registry,VerifiedSealedRecipeRegistry):
            raise TypeError("verified_sealed_recipe_registry_required")
        self.bound_planner=ProofBoundDedupedOutcomeRecipePlanner(planner,binding_registry,sealed_recipe_registry)
        self.bridge=SealedCatalogPlannerPreflightBridge(self.bound_planner,preflight,sealed_recipe_registry)

    @staticmethod
    def _require_proof_bound(proposal):
        p=dict(proposal or {}); reasons=[]
        if p.get("source")!="verified_deduped_outcome_learning_reviewed_binding": reasons.append("reviewed_binding_source_required")
        if p.get("reviewed_deduped_outcome_binding_applied") is not True: reasons.append("reviewed_binding_marker_required")
        if p.get("proof_bound_reviewed_recipe_binding") is not True: reasons.append("proof_bound_reviewed_recipe_binding_required")
        if p.get("distinct_recurrence_proof_bound_to_reviewed_recipe") is not True: reasons.append("proof_bound_to_reviewed_recipe_required")
        for key in ("distinct_recurrence_proof_fingerprint","distinct_recurrence_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(p.get(key) or ""))!=64: reasons.append(key+"_required")
        if int(p.get("distinct_recurrence_unique_outcome_count") or 0)<2: reasons.append("minimum_distinct_recurrence_required")
        if p.get("executable") is True: reasons.append("proposal_must_remain_advisory")
        if p.get("advisory_only") is not True: reasons.append("advisory_marker_required")
        return tuple(dict.fromkeys(reasons))

    def prepare_next(self,system_version=None):
        result=self.bridge.prepare_next(system_version=system_version)
        planner=dict(result.get("planner") or {}); proposal=dict(planner.get("recommended") or {})
        reasons=self._require_proof_bound(proposal)
        if reasons: raise ProofBoundRecipePreflightError("|".join(reasons))
        recipe=dict(result.get("recipe") or {}); plan=dict((result.get("preflight") or {}).get("plan") or {})
        if str(recipe.get("proposal_id") or "")!=str(proposal.get("proposal_id") or ""): raise ProofBoundRecipePreflightError("bound_recipe_proposal_mismatch")
        if str(plan.get("proposal_id") or "")!=str(recipe.get("proposal_id") or ""): raise ProofBoundRecipePreflightError("preflight_plan_proposal_mismatch")
        return {**result,
            "proof_bound_recipe_preflight":True,
            "distinct_recurrence_proof_fingerprint":proposal["distinct_recurrence_proof_fingerprint"],
            "distinct_recurrence_provenance_fingerprint":proposal["distinct_recurrence_provenance_fingerprint"],
            "distinct_recurrence_unique_outcome_count":int(proposal["distinct_recurrence_unique_outcome_count"]),
            "learned_recipe_fingerprint":proposal["learned_recipe_fingerprint"],
            "execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
