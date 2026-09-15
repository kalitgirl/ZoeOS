from __future__ import annotations
from .outcome_recipe_binder import BoundOutcomeRecipePlanner,ReviewedOutcomeRecipeBindingRegistry
from .sealed_recipe_bridge import SealedCatalogPlannerPreflightBridge,VerifiedSealedRecipeRegistry
class OutcomeRecipePreflightError(ValueError): pass
class ReviewedOutcomeRecipePreflight:
    def __init__(self,outcome_planner,binding_registry,sealed_recipe_registry,preflight):
        if not isinstance(binding_registry,ReviewedOutcomeRecipeBindingRegistry): raise OutcomeRecipePreflightError("reviewed_outcome_binding_registry_required")
        if not isinstance(sealed_recipe_registry,VerifiedSealedRecipeRegistry): raise OutcomeRecipePreflightError("verified_sealed_registry_required")
        self.bridge=SealedCatalogPlannerPreflightBridge(BoundOutcomeRecipePlanner(outcome_planner,binding_registry,sealed_recipe_registry),preflight,sealed_recipe_registry)
    def prepare_next(self,*,system_version=None):
        result=self.bridge.prepare_next(system_version=system_version); proposal=dict((result.get("planner") or {}).get("recommended") or {})
        if proposal.get("source")!="verified_outcome_learning_reviewed_binding": raise OutcomeRecipePreflightError("reviewed_outcome_binding_required")
        if proposal.get("reviewed_outcome_binding_applied") is not True: raise OutcomeRecipePreflightError("reviewed_outcome_binding_marker_required")
        if proposal.get("executable") is True: raise OutcomeRecipePreflightError("outcome_preflight_must_remain_advisory")
        recipe=dict(result.get("recipe") or {})
        if recipe.get("proposal_id")!=proposal.get("proposal_id"): raise OutcomeRecipePreflightError("bound_recipe_proposal_mismatch")
        return {**result,"outcome_recipe_preflight":True,"original_learned_proposal_id":proposal.get("original_learned_proposal_id"),"learned_recipe_fingerprint":proposal.get("reviewed_outcome_binding_recipe_fingerprint"),"learned_failure_key":proposal.get("reviewed_outcome_binding_failure_key"),"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
