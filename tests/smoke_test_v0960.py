import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.deduped_outcome_recipe_binder import ReviewedDedupedOutcomeRecipeBindingRegistry
from zoeos_integration.sealed_recipe_bridge import VerifiedSealedRecipeRegistry,SealedRecipeBridgeError
from zoeos_integration.proof_bound_sealed_recipe_preflight import ProofBoundSealedRecipePreflightBridge,ProofBoundRecipePreflightError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
RECIPE="a"*64; PROOF="b"*64; PROV="c"*64
class Planner:
    def propose(self):
        return {"state":{"legacy":"kept"},"recommended":{"proposal_id":"learned-hardening","score":98,"source":"verified_deduped_promotion_outcome_learning","learning_scope":"learned_recipe","learned_recipe_fingerprint":RECIPE,"failure_key":"promotion_release_not_observed","dedupe_contract":"outcome_fingerprint","distinct_recurrence_proof_verified":True,"distinct_recurrence_proof_fingerprint":PROOF,"distinct_recurrence_provenance_fingerprint":PROV,"distinct_recurrence_unique_outcome_count":2,"executable":False,"advisory_only":True,"blocked_by":[]},"alternatives":[]}
class Preflight:
    def __init__(self,ready=True): self.ready=ready; self.calls=[]
    def prepare(self,proposal,*,touched_files,required_tests,system_version=None):
        self.calls.append((proposal,list(touched_files),list(required_tests),system_version))
        return {"plan":{"proposal_id":proposal["proposal_id"],"touched_files":list(touched_files),"required_tests":list(required_tests)},"report":{"ready_to_stage":self.ready,"snapshot_fingerprint":"d"*64,"plan_fingerprint":"e"*64}}
def seal(cat):
    recipes=[]
    for raw in cat["recipes"]:
        recipes.append({"proposal_id":raw["proposal_id"],"touched_files":sorted(raw["touched_files"]),"required_tests":sorted(raw["required_tests"])})
    recipes.sort(key=lambda x:x["proposal_id"]); material={"schema_version":1,"component_version":cat["component_version"],"recipes":recipes}; out=dict(cat); out["schema_version"]=1; out["catalog_fingerprint"]=hashlib.sha256(c(material)).hexdigest(); return out
sealed_id="sealed-regression"
bindings=ReviewedDedupedOutcomeRecipeBindingRegistry([{"learned_proposal_id":"learned-hardening","learned_recipe_fingerprint":RECIPE,"failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":sealed_id}])
catalog=seal({"component_version":"0.96.0","recipes":[{"proposal_id":sealed_id,"touched_files":["tests/regression.py","zoeos_integration/target.py"],"required_tests":["compile","smoke"]}]})
registry=VerifiedSealedRecipeRegistry(catalog); pf=Preflight(True)
res=ProofBoundSealedRecipePreflightBridge(Planner(),bindings,registry,pf).prepare_next(system_version="0.96.0")
assert res["proof_bound_recipe_preflight"] is True
assert res["distinct_recurrence_proof_fingerprint"]==PROOF
assert res["distinct_recurrence_provenance_fingerprint"]==PROV
assert res["distinct_recurrence_unique_outcome_count"]==2
assert res["learned_recipe_fingerprint"]==RECIPE
assert res["ready_to_stage"] is True
assert pf.calls[0][1]==["tests/regression.py","zoeos_integration/target.py"]
assert pf.calls[0][2]==["compile","smoke"]
for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"): assert res[k] is False
blocked=ProofBoundSealedRecipePreflightBridge(Planner(),bindings,registry,Preflight(False)).prepare_next(); assert blocked["ready_to_stage"] is False
class Ungated(Planner):
    def propose(self):
        r=super().propose(); r["recommended"].pop("distinct_recurrence_proof_verified"); return r
try: ProofBoundSealedRecipePreflightBridge(Ungated(),bindings,registry,Preflight()).prepare_next(); raise AssertionError
except Exception as exc: assert "distinct_recurrence_proof_verified_required" in str(exc)
class One(Planner):
    def propose(self):
        r=super().propose(); r["recommended"]["distinct_recurrence_unique_outcome_count"]=1; return r
try: ProofBoundSealedRecipePreflightBridge(One(),bindings,registry,Preflight()).prepare_next(); raise AssertionError
except Exception as exc: assert "minimum_distinct_recurrence_required" in str(exc)
tam=json.loads(json.dumps(catalog)); tam["recipes"][0]["required_tests"].append("extra")
try: VerifiedSealedRecipeRegistry(tam); raise AssertionError
except SealedRecipeBridgeError as exc: assert str(exc)=="catalog_fingerprint_mismatch"
print(json.dumps({"proof_bound_binding_reaches_preflight":"pass","proof_fingerprint_preserved":"pass","provenance_fingerprint_preserved":"pass","unique_outcome_count_preserved":"pass","sealed_recipe_scope_and_tests_authoritative":"pass","preflight_readiness_authoritative":"pass","ungated_learning_rejected":"pass","insufficient_recurrence_rejected":"pass","catalog_tamper_rejected":"pass","no_execution_staging_push_merge_or_promotion_authority":"pass"},indent=2))
