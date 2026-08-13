from __future__ import annotations
from dataclasses import dataclass,asdict
import re

class LearnedRecipeBindingError(ValueError): pass

@dataclass(frozen=True)
class LearnedRecipeBinding:
    learned_proposal_id:str
    learned_recipe_fingerprint:str
    failure_key:str
    sealed_recipe_proposal_id:str
    def to_dict(self): return asdict(self)

class ReviewedLearnedRecipeBindingRegistry:
    def __init__(self,bindings):
        self._bindings={}
        for raw in bindings or []:
            item=dict(raw or {})
            if item.get("commands") or item.get("shell") or item.get("script"):
                raise LearnedRecipeBindingError("binding_commands_forbidden")
            fp=str(item.get("learned_recipe_fingerprint") or "")
            if not re.fullmatch(r"[0-9a-fA-F]{64}",fp):
                raise LearnedRecipeBindingError("learned_recipe_fingerprint_invalid")
            fp=fp.lower()
            failure=str(item.get("failure_key") or "").strip()
            if not failure: raise LearnedRecipeBindingError("failure_key_required")
            learned=str(item.get("learned_proposal_id") or "").strip()
            if not learned: raise LearnedRecipeBindingError("learned_proposal_id_required")
            sealed=str(item.get("sealed_recipe_proposal_id") or "").strip()
            if not sealed: raise LearnedRecipeBindingError("sealed_recipe_proposal_id_required")
            key=(fp,failure)
            if key in self._bindings:
                raise LearnedRecipeBindingError("duplicate_binding:"+fp+":"+failure)
            self._bindings[key]=LearnedRecipeBinding(learned,fp,failure,sealed)
    def get(self,recipe_fingerprint,failure_key):
        return self._bindings.get((str(recipe_fingerprint or "").lower(),str(failure_key or "")))

class BoundLearnedRecipePlanner:
    def __init__(self,planner,bindings,sealed_recipe_registry):
        self.planner=planner
        self.bindings=bindings
        self.sealed_recipe_registry=sealed_recipe_registry
    def propose(self):
        result=dict(self.planner.propose() or {})
        proposal=dict(result.get("recommended") or {})
        if proposal.get("source")!="verified_recipe_promotion_learning":
            return result
        if proposal.get("executable") is True:
            raise LearnedRecipeBindingError("learned_proposal_must_be_advisory")
        fp=str(proposal.get("recipe_fingerprint") or "").lower()
        failure=str(proposal.get("failure_key") or "")
        binding=self.bindings.get(fp,failure)
        if binding is None:
            raise LearnedRecipeBindingError("no_reviewed_binding:"+fp+":"+failure)
        if str(proposal.get("proposal_id") or "")!=binding.learned_proposal_id:
            raise LearnedRecipeBindingError("learned_proposal_id_mismatch")
        sealed=self.sealed_recipe_registry.get(binding.sealed_recipe_proposal_id)
        if sealed is None:
            raise LearnedRecipeBindingError("sealed_recipe_missing:"+binding.sealed_recipe_proposal_id)
        adapted=dict(proposal)
        adapted.update({
            "original_learned_proposal_id":proposal["proposal_id"],
            "proposal_id":binding.sealed_recipe_proposal_id,
            "reviewed_binding_applied":True,
            "reviewed_binding_recipe_fingerprint":fp,
            "reviewed_binding_failure_key":failure,
            "executable":False,
            "advisory_only":True,
            "source":"verified_recipe_learning_reviewed_binding",
        })
        state=dict(result.get("state") or {})
        state.update({
            "reviewed_recipe_binding_applied":True,
            "reviewed_recipe_binding_source_proposal_id":binding.learned_proposal_id,
            "reviewed_recipe_binding_target_proposal_id":binding.sealed_recipe_proposal_id,
        })
        return {"state":state,"recommended":adapted,"alternatives":[dict(x) for x in (result.get("alternatives") or [])]}
