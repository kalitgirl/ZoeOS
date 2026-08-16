import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.deduped_outcome_recipe_binder import (
    ReviewedDedupedOutcomeRecipeBindingRegistry,
    BoundDedupedOutcomeRecipePlanner,
    DedupedOutcomeRecipeBindingError,
)

recipe="a"*64
learned_id="harden_deduped_recipe_aaaaaaaaaaaa_promotion_release_not_observed"
sealed_id="harden_promotion_promotion_release_not_observed"

class Planner:
    def __init__(self,p): self.p=dict(p)
    def propose(self):
        return {"state":{"promotion_outcome_learning_dedupe_contract":"outcome_fingerprint"},
                "recommended":dict(self.p),"alternatives":[]}
class Registry:
    def __init__(self,ids): self.ids=set(ids)
    def get(self,pid):
        return {"proposal_id":pid} if pid in self.ids else None

static={"proposal_id":"static_safe_step","source":"static","executable":False}
bindings=ReviewedDedupedOutcomeRecipeBindingRegistry([{
    "learned_proposal_id":learned_id,
    "learned_recipe_fingerprint":recipe,
    "failure_key":"promotion_release_not_observed",
    "sealed_recipe_proposal_id":sealed_id,
}])

# A static recommendation, which is what v0.80 returns before true recurrence,
# passes through and cannot be bound.
unchanged=BoundDedupedOutcomeRecipePlanner(
    Planner(static),bindings,Registry({sealed_id})
).propose()
assert unchanged["recommended"]==static

learned={
    "proposal_id":learned_id,
    "source":"verified_deduped_promotion_outcome_learning",
    "learning_scope":"learned_recipe",
    "learned_recipe_fingerprint":recipe,
    "failure_key":"promotion_release_not_observed",
    "dedupe_contract":"outcome_fingerprint",
    "executable":False,
    "advisory_only":True,
}
bound=BoundDedupedOutcomeRecipePlanner(
    Planner(learned),bindings,Registry({sealed_id})
).propose()
assert bound["recommended"]["proposal_id"]==sealed_id
assert bound["recommended"]["original_learned_proposal_id"]==learned_id
assert bound["recommended"]["source"]=="verified_deduped_outcome_learning_reviewed_binding"
assert bound["recommended"]["executable"] is False
assert bound["recommended"]["advisory_only"] is True
assert bound["state"]["reviewed_deduped_outcome_binding_dedupe_contract"]=="outcome_fingerprint"

bad=dict(learned); bad["dedupe_contract"]="none"
try:
    BoundDedupedOutcomeRecipePlanner(
        Planner(bad),bindings,Registry({sealed_id})
    ).propose()
    raise AssertionError
except DedupedOutcomeRecipeBindingError as e:
    assert str(e)=="dedupe_contract_required"

bad=dict(learned); bad["learned_recipe_fingerprint"]="b"*64
try:
    BoundDedupedOutcomeRecipePlanner(
        Planner(bad),bindings,Registry({sealed_id})
    ).propose()
    raise AssertionError
except DedupedOutcomeRecipeBindingError as e:
    assert "no_reviewed_binding:" in str(e)

try:
    BoundDedupedOutcomeRecipePlanner(
        Planner(learned),bindings,Registry(set())
    ).propose()
    raise AssertionError
except DedupedOutcomeRecipeBindingError as e:
    assert str(e)=="sealed_recipe_missing:"+sealed_id

for field in ("commands","command","shell","script","steps"):
    item={
        "learned_proposal_id":learned_id,
        "learned_recipe_fingerprint":recipe,
        "failure_key":"promotion_release_not_observed",
        "sealed_recipe_proposal_id":sealed_id,
        field:["unsafe"],
    }
    try:
        ReviewedDedupedOutcomeRecipeBindingRegistry([item])
        raise AssertionError
    except DedupedOutcomeRecipeBindingError as e:
        assert str(e)=="binding_execution_content_forbidden:"+field

print(json.dumps({
    "pre_recurrence_static_advice_not_bound":"pass",
    "deduped_recipe_recommendation_bound":"pass",
    "dedupe_contract_required":"pass",
    "wrong_recipe_identity_rejected":"pass",
    "sealed_recipe_must_preexist":"pass",
    "execution_content_in_binding_rejected":"pass",
    "bound_recommendation_remains_non_executable":"pass"
},indent=2))
