import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_recipe_binder import ReviewedLearnedRecipeBindingRegistry,BoundLearnedRecipePlanner,LearnedRecipeBindingError

fp="a"*64
learned="harden_recipe_aaaaaaaaaaaa_promotion_release_not_observed"
sealed_id="harden_promotion_promotion_release_not_observed"

class Planner:
    def __init__(self,p): self.p=dict(p)
    def propose(self): return {"state":{"control_files_ok":True},"recommended":dict(self.p),"alternatives":[]}
class Registry:
    def __init__(self,ids): self.ids=set(ids)
    def get(self,pid): return object() if pid in self.ids else None

bindings=ReviewedLearnedRecipeBindingRegistry([{
 "learned_proposal_id":learned,
 "learned_recipe_fingerprint":fp,
 "failure_key":"promotion_release_not_observed",
 "sealed_recipe_proposal_id":sealed_id,
}])
proposal={"proposal_id":learned,"source":"verified_recipe_promotion_learning","recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","executable":False,"advisory_only":True}
r=BoundLearnedRecipePlanner(Planner(proposal),bindings,Registry({sealed_id})).propose()
assert r["recommended"]["proposal_id"]==sealed_id and r["recommended"]["executable"] is False

static={"proposal_id":"static_safe_step","source":"static","executable":False}
assert BoundLearnedRecipePlanner(Planner(static),bindings,Registry({sealed_id})).propose()["recommended"]==static

for mutation,reason in [
 ({"recipe_fingerprint":"b"*64},"no_reviewed_binding:"),
 ({"failure_key":"promotion_ref_mismatch"},"no_reviewed_binding:"),
 ({"proposal_id":"different"},"learned_proposal_id_mismatch"),
]:
    bad=dict(proposal); bad.update(mutation)
    try: BoundLearnedRecipePlanner(Planner(bad),bindings,Registry({sealed_id})).propose(); raise AssertionError
    except LearnedRecipeBindingError as e: assert reason in str(e)

try: BoundLearnedRecipePlanner(Planner(proposal),bindings,Registry(set())).propose(); raise AssertionError
except LearnedRecipeBindingError as e: assert str(e)=="sealed_recipe_missing:"+sealed_id

bad=dict(proposal); bad["executable"]=True
try: BoundLearnedRecipePlanner(Planner(bad),bindings,Registry({sealed_id})).propose(); raise AssertionError
except LearnedRecipeBindingError as e: assert str(e)=="learned_proposal_must_be_advisory"

try:
 ReviewedLearnedRecipeBindingRegistry([{"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed_id,"commands":["rm -rf ."]}]); raise AssertionError
except LearnedRecipeBindingError as e: assert str(e)=="binding_commands_forbidden"

try:
 ReviewedLearnedRecipeBindingRegistry([
  {"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed_id},
  {"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed_id},
 ]); raise AssertionError
except LearnedRecipeBindingError as e: assert str(e).startswith("duplicate_binding:")

print(json.dumps({
 "exact_binding_applied":"pass",
 "bound_proposal_non_executable":"pass",
 "unrelated_output_preserved":"pass",
 "wrong_recipe_fingerprint_rejected":"pass",
 "wrong_failure_key_rejected":"pass",
 "proposal_id_drift_rejected":"pass",
 "sealed_recipe_required":"pass",
 "executable_learning_rejected":"pass",
 "command_binding_rejected":"pass",
 "duplicate_binding_rejected":"pass"
},indent=2))
