from dataclasses import dataclass,asdict
import re

class DedupedOutcomeRecipeBindingError(ValueError):
    pass

@dataclass(frozen=True)
class DedupedOutcomeRecipeBinding:
    learned_proposal_id:str
    learned_recipe_fingerprint:str
    failure_key:str
    sealed_recipe_proposal_id:str
    def to_dict(self):
        return asdict(self)

class ReviewedDedupedOutcomeRecipeBindingRegistry:
    """Declarative reviewed bindings for v0.80 deduplicated recipe advice."""

    def __init__(self,bindings):
        self._bindings={}
        for raw in bindings or []:
            item=dict(raw or {})
            for forbidden in ("commands","command","shell","script","steps"):
                if item.get(forbidden):
                    raise DedupedOutcomeRecipeBindingError(
                        "binding_execution_content_forbidden:"+forbidden
                    )
            fp=str(item.get("learned_recipe_fingerprint") or "").lower()
            if not re.fullmatch(r"[0-9a-f]{64}",fp):
                raise DedupedOutcomeRecipeBindingError(
                    "learned_recipe_fingerprint_invalid"
                )
            key=str(item.get("failure_key") or "").strip()
            learned=str(item.get("learned_proposal_id") or "").strip()
            sealed=str(item.get("sealed_recipe_proposal_id") or "").strip()
            if not key:
                raise DedupedOutcomeRecipeBindingError("failure_key_required")
            if not learned:
                raise DedupedOutcomeRecipeBindingError(
                    "learned_proposal_id_required"
                )
            if not sealed:
                raise DedupedOutcomeRecipeBindingError(
                    "sealed_recipe_proposal_id_required"
                )
            identity=(fp,key)
            if identity in self._bindings:
                raise DedupedOutcomeRecipeBindingError(
                    "duplicate_binding:"+fp+":"+key
                )
            self._bindings[identity]=DedupedOutcomeRecipeBinding(
                learned,fp,key,sealed
            )

    def get(self,recipe_fingerprint,failure_key):
        return self._bindings.get((
            str(recipe_fingerprint or "").lower(),
            str(failure_key or ""),
        ))

class BoundDedupedOutcomeRecipePlanner:
    """
    Bind only v0.80 recipe-specific recommendations whose dedupe contract is
    outcome_fingerprint. No recipe is created dynamically and no action executes.
    """

    def __init__(self,planner,binding_registry,sealed_recipe_registry):
        if not isinstance(
            binding_registry,
            ReviewedDedupedOutcomeRecipeBindingRegistry,
        ):
            raise TypeError(
                "reviewed_deduped_outcome_recipe_binding_registry_required"
            )
        self.planner=planner
        self.binding_registry=binding_registry
        self.sealed_recipe_registry=sealed_recipe_registry

    def propose(self):
        result=dict(self.planner.propose() or {})
        proposal=dict(result.get("recommended") or {})

        if (
            proposal.get("source")
            != "verified_deduped_promotion_outcome_learning"
            or proposal.get("learning_scope")!="learned_recipe"
        ):
            return result

        if proposal.get("dedupe_contract")!="outcome_fingerprint":
            raise DedupedOutcomeRecipeBindingError(
                "dedupe_contract_required"
            )
        if proposal.get("executable") is True:
            raise DedupedOutcomeRecipeBindingError(
                "learned_proposal_must_be_advisory"
            )
        if proposal.get("advisory_only") is not True:
            raise DedupedOutcomeRecipeBindingError(
                "learned_proposal_advisory_marker_required"
            )

        fp=str(proposal.get("learned_recipe_fingerprint") or "").lower()
        key=str(proposal.get("failure_key") or "")
        binding=self.binding_registry.get(fp,key)
        if binding is None:
            raise DedupedOutcomeRecipeBindingError(
                "no_reviewed_binding:"+fp+":"+key
            )
        if str(proposal.get("proposal_id") or "")!=binding.learned_proposal_id:
            raise DedupedOutcomeRecipeBindingError(
                "learned_proposal_id_mismatch"
            )
        if self.sealed_recipe_registry.get(
            binding.sealed_recipe_proposal_id
        ) is None:
            raise DedupedOutcomeRecipeBindingError(
                "sealed_recipe_missing:"+binding.sealed_recipe_proposal_id
            )

        adapted=dict(proposal)
        adapted.update({
            "original_learned_proposal_id":proposal["proposal_id"],
            "proposal_id":binding.sealed_recipe_proposal_id,
            "reviewed_deduped_outcome_binding_applied":True,
            "reviewed_deduped_outcome_binding_recipe_fingerprint":fp,
            "reviewed_deduped_outcome_binding_failure_key":key,
            "source":
                "verified_deduped_outcome_learning_reviewed_binding",
            "executable":False,
            "advisory_only":True,
        })
        state=dict(result.get("state") or {})
        state.update({
            "reviewed_deduped_outcome_binding_applied":True,
            "reviewed_deduped_outcome_binding_source_proposal_id":
                binding.learned_proposal_id,
            "reviewed_deduped_outcome_binding_target_proposal_id":
                binding.sealed_recipe_proposal_id,
            "reviewed_deduped_outcome_binding_dedupe_contract":
                "outcome_fingerprint",
        })
        return {
            "state":state,
            "recommended":adapted,
            "alternatives":[
                dict(x) for x in (result.get("alternatives") or [])
            ],
        }
