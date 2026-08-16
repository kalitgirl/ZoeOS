import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_recipe_binder import ReviewedOutcomeRecipeBindingRegistry,BoundOutcomeRecipePlanner,OutcomeRecipeBindingError
fp="a"*64
learned="harden_outcome_recipe_aaaaaaaaaaaa_promotion_release_not_observed"
sealed="harden_promotion_promotion_release_not_observed"
class Planner:
    def __init__(self,p): self.p=dict(p)
    def propose(self): return {"state":{"promotion_outcome_learning_status":"verified"},"recommended":dict(self.p),"alternatives":[]}
class Registry:
    def __init__(self,ids): self.ids=set(ids)
    def get(self,pid): return {"proposal_id":pid} if pid in self.ids else None
bindings=ReviewedOutcomeRecipeBindingRegistry([{"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed}])
proposal={"proposal_id":learned,"source":"verified_promotion_outcome_learning","learning_scope":"learned_recipe","learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","executable":False,"advisory_only":True}
r=BoundOutcomeRecipePlanner(Planner(proposal),bindings,Registry({sealed})).propose()
assert r["recommended"]["proposal_id"]==sealed
assert r["recommended"]["source"]=="verified_outcome_learning_reviewed_binding"
assert r["recommended"]["executable"] is False
for source,scope in (("static",None),("control_plane",None),("verified_promotion_outcome_learning","global")):
    p={"proposal_id":"existing","source":source,"learning_scope":scope,"executable":False}
    assert BoundOutcomeRecipePlanner(Planner(p),bindings,Registry({sealed})).propose()["recommended"]==p
for mut,reason in [({"learned_recipe_fingerprint":"b"*64},"no_reviewed_binding:"),({"failure_key":"promotion_ref_mismatch"},"no_reviewed_binding:"),({"proposal_id":"different"},"learned_proposal_id_mismatch")]:
    p=dict(proposal);p.update(mut)
    try: BoundOutcomeRecipePlanner(Planner(p),bindings,Registry({sealed})).propose();raise AssertionError
    except OutcomeRecipeBindingError as e: assert reason in str(e)
try: BoundOutcomeRecipePlanner(Planner(proposal),bindings,Registry(set())).propose();raise AssertionError
except OutcomeRecipeBindingError as e: assert str(e)=="sealed_recipe_missing:"+sealed
for mut,reason in [({"executable":True},"learned_proposal_must_be_advisory"),({"advisory_only":False},"learned_proposal_advisory_marker_required")]:
    p=dict(proposal);p.update(mut)
    try: BoundOutcomeRecipePlanner(Planner(p),bindings,Registry({sealed})).propose();raise AssertionError
    except OutcomeRecipeBindingError as e: assert str(e)==reason
for field in ("commands","command","shell","script","steps"):
    try: ReviewedOutcomeRecipeBindingRegistry([{"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed,field:["unsafe"]}]);raise AssertionError
    except OutcomeRecipeBindingError as e: assert str(e)=="binding_execution_content_forbidden:"+field
try:
    ReviewedOutcomeRecipeBindingRegistry([{"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed},{"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed}]);raise AssertionError
except OutcomeRecipeBindingError as e: assert str(e).startswith("duplicate_binding:")
try: BoundOutcomeRecipePlanner(Planner(proposal),object(),Registry({sealed}));raise AssertionError
except TypeError as e: assert str(e)=="reviewed_outcome_recipe_binding_registry_required"
print(json.dumps({"exact_outcome_binding_applied":"pass","bound_proposal_remains_non_executable":"pass","non_recipe_recommendations_preserved":"pass","wrong_recipe_fingerprint_rejected":"pass","wrong_failure_key_rejected":"pass","learned_proposal_id_drift_rejected":"pass","sealed_recipe_existence_required":"pass","executable_learning_rejected":"pass","advisory_marker_required":"pass","execution_content_in_binding_rejected":"pass","duplicate_binding_rejected":"pass","arbitrary_binding_registry_rejected":"pass"},indent=2))
