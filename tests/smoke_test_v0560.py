import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.learned_recipe_binder import ReviewedLearnedRecipeBindingRegistry, LearnedRecipeBindingError
from zoeos_integration.sealed_recipe_bridge import VerifiedSealedRecipeRegistry, SealedRecipeBridgeError
from zoeos_integration.learned_recipe_preflight import ReviewedLearnedRecipePreflight, LearnedRecipePreflightError

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def seal(catalog):
    recipes=[]
    for raw in catalog["recipes"]:
        recipes.append({"proposal_id":raw["proposal_id"],"touched_files":sorted(raw["touched_files"]),"required_tests":sorted(raw["required_tests"])})
    recipes.sort(key=lambda x:x["proposal_id"])
    material={"schema_version":1,"component_version":catalog["component_version"],"recipes":recipes}
    out=json.loads(json.dumps(catalog));out["schema_version"]=1;out["catalog_fingerprint"]=hashlib.sha256(canonical(material)).hexdigest();return out

class LearnedPlanner:
    def __init__(self,p): self.p=dict(p)
    def propose(self): return {"state":{"recipe_promotion_learning_status":"verified"},"recommended":dict(self.p),"alternatives":[]}
class Preflight:
    def __init__(self,ready=True): self.ready=ready;self.calls=[]
    def prepare(self,proposal,*,touched_files,required_tests,system_version=None):
        self.calls.append({"proposal":dict(proposal),"touched_files":list(touched_files),"required_tests":list(required_tests),"system_version":system_version})
        return {"snapshot":{"fingerprint":"1"*64},"plan":{"proposal_id":proposal["proposal_id"],"touched_files":list(touched_files),"required_tests":list(required_tests)},"report":{"ready_to_stage":self.ready,"reasons":[] if self.ready else ["guard_block"],"snapshot_fingerprint":"1"*64,"plan_fingerprint":"2"*64}}

fp="a"*64
learned_id="harden_recipe_aaaaaaaaaaaa_promotion_release_not_observed"
sealed_id="harden_promotion_promotion_release_not_observed"
catalog=seal({"component_version":"0.56.0","recipes":[{"proposal_id":sealed_id,"touched_files":["tests/smoke_test_v0390.py","zoeos_integration/promotion_history_advisor.py"],"required_tests":["compile","smoke"]}]})
registry=VerifiedSealedRecipeRegistry(catalog)
bindings=ReviewedLearnedRecipeBindingRegistry([{"learned_proposal_id":learned_id,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed_id}])
proposal={"proposal_id":learned_id,"title":"Harden learned recipe blocker","reason":"verified recurring recipe failure","success_condition":"regression passes","source":"verified_recipe_promotion_learning","recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","executable":False,"advisory_only":True}

pf=Preflight(True)
r=ReviewedLearnedRecipePreflight(LearnedPlanner(proposal),bindings,registry,pf).prepare_next(system_version="0.56.0")
assert r["learned_recipe_preflight"] is True and r["ready_to_stage"] is True and r["execution_authority"] is False
assert r["original_learned_proposal_id"]==learned_id and r["learned_recipe_fingerprint"]==fp
assert r["recipe"]["proposal_id"]==sealed_id and r["planner"]["recommended"]["proposal_id"]==sealed_id
assert pf.calls[0]["touched_files"]==["tests/smoke_test_v0390.py","zoeos_integration/promotion_history_advisor.py"]
assert pf.calls[0]["required_tests"]==["compile","smoke"]

blocked=ReviewedLearnedRecipePreflight(LearnedPlanner(proposal),bindings,registry,Preflight(False)).prepare_next(system_version="0.56.0")
assert blocked["ready_to_stage"] is False and blocked["preflight"]["report"]["reasons"]==["guard_block"]

for mutation in ({"recipe_fingerprint":"b"*64},{"failure_key":"promotion_ref_mismatch"}):
    bad=dict(proposal);bad.update(mutation)
    try: ReviewedLearnedRecipePreflight(LearnedPlanner(bad),bindings,registry,Preflight()).prepare_next();raise AssertionError
    except LearnedRecipeBindingError as e: assert "no_reviewed_binding:" in str(e)

tampered=json.loads(json.dumps(catalog));tampered["recipes"][0]["required_tests"].append("extra")
try: VerifiedSealedRecipeRegistry(tampered);raise AssertionError
except SealedRecipeBridgeError as e: assert str(e)=="catalog_fingerprint_mismatch"

empty=VerifiedSealedRecipeRegistry(seal({"component_version":"0.56.0","recipes":[{"proposal_id":"other_recipe","touched_files":["tests/other.py"],"required_tests":["smoke"]}]}))
try: ReviewedLearnedRecipePreflight(LearnedPlanner(proposal),bindings,empty,Preflight()).prepare_next();raise AssertionError
except LearnedRecipeBindingError as e: assert str(e)=="sealed_recipe_missing:"+sealed_id

ex=dict(proposal);ex["executable"]=True
try: ReviewedLearnedRecipePreflight(LearnedPlanner(ex),bindings,registry,Preflight()).prepare_next();raise AssertionError
except LearnedRecipeBindingError as e: assert str(e)=="learned_proposal_must_be_advisory"

static={"proposal_id":sealed_id,"title":"Static","reason":"static","success_condition":"passes","source":"static","executable":False}
try: ReviewedLearnedRecipePreflight(LearnedPlanner(static),bindings,registry,Preflight()).prepare_next();raise AssertionError
except LearnedRecipePreflightError as e: assert str(e)=="reviewed_learned_binding_required"

print(json.dumps({"exact_learned_failure_prepares_real_preflight":"pass","sealed_recipe_scope_and_tests_used":"pass","learned_proposal_remains_non_executable":"pass","existing_preflight_authority_preserved":"pass","wrong_recipe_fingerprint_rejected":"pass","wrong_failure_key_rejected":"pass","tampered_catalog_rejected":"pass","missing_sealed_target_rejected":"pass","executable_learned_proposal_rejected":"pass","non_learned_proposal_not_mislabeled":"pass"},indent=2))
