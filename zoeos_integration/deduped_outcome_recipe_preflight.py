from __future__ import annotations

class DedupedOutcomeRecipePreflightError(ValueError):
    pass

class DedupedOutcomeRecipePreflight:
    """Prepare, but never execute, a sealed preflight for a v0.81 reviewed
    binding that originated from v0.80 outcome_fingerprint-deduplicated
    recurrence."""

    def __init__(self, bound_planner, sealed_recipe_registry, preflight):
        self.bound_planner=bound_planner
        self.sealed_recipe_registry=sealed_recipe_registry
        self.preflight=preflight

    def prepare_next(self, *, system_version=None):
        planner_result=dict(self.bound_planner.propose() or {})
        proposal=dict(planner_result.get("recommended") or {})
        if proposal.get("source")!="verified_deduped_outcome_learning_reviewed_binding":
            raise DedupedOutcomeRecipePreflightError("reviewed_deduped_outcome_binding_required")
        if proposal.get("reviewed_deduped_outcome_binding_applied") is not True:
            raise DedupedOutcomeRecipePreflightError("reviewed_deduped_outcome_binding_marker_required")
        if proposal.get("dedupe_contract")!="outcome_fingerprint":
            raise DedupedOutcomeRecipePreflightError("outcome_fingerprint_dedupe_contract_required")
        if proposal.get("executable") is True or proposal.get("advisory_only") is not True:
            raise DedupedOutcomeRecipePreflightError("proposal_must_remain_advisory")
        pid=str(proposal.get("proposal_id") or "")
        recipe=self.sealed_recipe_registry.get(pid)
        if recipe is None:
            raise DedupedOutcomeRecipePreflightError("sealed_recipe_missing:"+pid)
        bundle=self.preflight.prepare(
            proposal,
            touched_files=list(recipe["touched_files"]),
            required_tests=list(recipe["required_tests"]),
            system_version=system_version,
        )
        return {
            "planner":planner_result,
            "recipe":dict(recipe),
            "preflight":bundle,
            "ready_to_stage":bool(bundle["report"]["ready_to_stage"]),
            "deduped_outcome_recipe_preflight":True,
            "dedupe_contract":"outcome_fingerprint",
            "original_learned_proposal_id":proposal.get("original_learned_proposal_id"),
            "learned_recipe_fingerprint":proposal.get("reviewed_deduped_outcome_binding_recipe_fingerprint"),
            "learned_failure_key":proposal.get("reviewed_deduped_outcome_binding_failure_key"),
            "execution_authority":False,
            "staging_authority":False,
            "push_authority":False,
            "merge_authority":False,
            "promotion_authority":False,
        }
