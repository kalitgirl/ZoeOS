from __future__ import annotations
from .learned_recipe_binder import BoundLearnedRecipePlanner
from .sealed_recipe_bridge import SealedCatalogPlannerPreflightBridge, VerifiedSealedRecipeRegistry

class LearnedRecipePreflightError(ValueError):
    pass

class ReviewedLearnedRecipePreflight:
    """Compose learned advice -> reviewed binding -> sealed recipe -> preflight."""
    def __init__(self,learned_planner,binding_registry,sealed_recipe_registry,preflight):
        if not isinstance(sealed_recipe_registry,VerifiedSealedRecipeRegistry):
            raise LearnedRecipePreflightError("verified_sealed_registry_required")
        self.bound_planner=BoundLearnedRecipePlanner(learned_planner,binding_registry,sealed_recipe_registry)
        self.bridge=SealedCatalogPlannerPreflightBridge(self.bound_planner,preflight,sealed_recipe_registry)

    def prepare_next(self,*,system_version=None):
        result=self.bridge.prepare_next(system_version=system_version)
        proposal=dict((result.get("planner") or {}).get("recommended") or {})
        if proposal.get("source")!="verified_recipe_learning_reviewed_binding":
            raise LearnedRecipePreflightError("reviewed_learned_binding_required")
        if proposal.get("reviewed_binding_applied") is not True:
            raise LearnedRecipePreflightError("reviewed_binding_marker_required")
        if proposal.get("executable") is True:
            raise LearnedRecipePreflightError("learned_preflight_must_remain_advisory")
        recipe=dict(result.get("recipe") or {})
        if recipe.get("proposal_id")!=proposal.get("proposal_id"):
            raise LearnedRecipePreflightError("bound_recipe_proposal_mismatch")
        return {**result,"learned_recipe_preflight":True,"original_learned_proposal_id":proposal.get("original_learned_proposal_id"),"learned_recipe_fingerprint":proposal.get("reviewed_binding_recipe_fingerprint"),"learned_failure_key":proposal.get("reviewed_binding_failure_key"),"execution_authority":False}
