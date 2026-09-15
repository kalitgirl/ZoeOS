import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_recipe_binder import ReviewedOutcomeRecipeBindingRegistry,OutcomeRecipeBindingError
from zoeos_integration.sealed_recipe_bridge import VerifiedSealedRecipeRegistry,SealedRecipeBridgeError
from zoeos_integration.outcome_recipe_preflight import ReviewedOutcomeRecipePreflight,OutcomeRecipePreflightError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def seal(cat):
    recipes=[{"proposal_id":x["proposal_id"],"touched_files":sorted(x["touched_files"]),"required_tests":sorted(x["required_tests"])} for x in cat["recipes"]]; recipes.sort(key=lambda x:x["proposal_id"]); out=json.loads(json.dumps(cat)); out["schema_version"]=1; out["catalog_fingerprint"]=hashlib.sha256(c({"schema_version":1,"component_version":cat["component_version"],"recipes":recipes})).hexdigest(); return out
class Planner:
    def __init__(self,p): self.p=dict(p)
    def propose(self): return {"state":{},"recommended":dict(self.p),"alternatives":[]}
class PF:
    def __init__(self,ready=True): self.ready=ready; self.calls=[]
    def prepare(self,p,*,touched_files,required_tests,system_version=None): self.calls.append((list(touched_files),list(required_tests))); return {"plan":{"proposal_id":p["proposal_id"],"touched_files":list(touched_files),"required_tests":list(required_tests)},"report":{"ready_to_stage":self.ready,"reasons":[] if self.ready else ["guard_block"],"snapshot_fingerprint":"1"*64,"plan_fingerprint":"2"*64}}
fp="a"*64; learned="harden_outcome_recipe_aaaaaaaaaaaa_promotion_release_not_observed"; sealed="harden_promotion_promotion_release_not_observed"
cat=seal({"component_version":"0.68.0","recipes":[{"proposal_id":sealed,"touched_files":["tests/smoke_test_v0640.py","zoeos_integration/learned_promotion_outcome.py"],"required_tests":["compile","smoke"]}]}); reg=VerifiedSealedRecipeRegistry(cat)
binds=ReviewedOutcomeRecipeBindingRegistry([{"learned_proposal_id":learned,"learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed}])
p={"proposal_id":learned,"source":"verified_promotion_outcome_learning","learning_scope":"learned_recipe","learned_recipe_fingerprint":fp,"failure_key":"promotion_release_not_observed","executable":False,"advisory_only":True}
pf=PF(); r=ReviewedOutcomeRecipePreflight(Planner(p),binds,reg,pf).prepare_next(system_version="0.68.0")
assert r["outcome_recipe_preflight"] is True and r["ready_to_stage"] is True and r["recipe"]["proposal_id"]==sealed
assert r["execution_authority"] is False and r["staging_authority"] is False and r["push_authority"] is False and r["merge_authority"] is False and r["promotion_authority"] is False
assert pf.calls[0]==(["tests/smoke_test_v0640.py","zoeos_integration/learned_promotion_outcome.py"],["compile","smoke"])
assert ReviewedOutcomeRecipePreflight(Planner(p),binds,reg,PF(False)).prepare_next()["ready_to_stage"] is False
for mut in ({"learned_recipe_fingerprint":"b"*64},{"failure_key":"other"}):
    q=dict(p); q.update(mut)
    try: ReviewedOutcomeRecipePreflight(Planner(q),binds,reg,PF()).prepare_next(); raise AssertionError
    except OutcomeRecipeBindingError: pass
generic=dict(p); generic["learning_scope"]="global"; generic["proposal_id"]=sealed
try: ReviewedOutcomeRecipePreflight(Planner(generic),binds,reg,PF()).prepare_next(); raise AssertionError
except OutcomeRecipePreflightError as e: assert str(e)=="reviewed_outcome_binding_required"
tam=json.loads(json.dumps(cat)); tam["recipes"][0]["required_tests"].append("extra")
try: VerifiedSealedRecipeRegistry(tam); raise AssertionError
except SealedRecipeBridgeError: pass
print("v0.68 smoke: PASS")
