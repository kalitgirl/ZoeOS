import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.sealed_recipe_bridge import VerifiedSealedRecipeRegistry,SealedCatalogPlannerPreflightBridge,SealedRecipeBridgeError

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def seal(c):
    recipes=[]
    for raw in c["recipes"]:
        recipes.append({"proposal_id":raw["proposal_id"],"touched_files":sorted(raw["touched_files"]),"required_tests":sorted(raw["required_tests"])})
    recipes.sort(key=lambda x:x["proposal_id"])
    material={"schema_version":1,"component_version":c["component_version"],"recipes":recipes}
    out=json.loads(json.dumps(c)); out["schema_version"]=1; out["catalog_fingerprint"]=hashlib.sha256(canonical(material)).hexdigest(); return out

class Planner:
    def __init__(self,p): self.p=p
    def propose(self): return {"state":{},"recommended":dict(self.p),"alternatives":[]}
class Preflight:
    def __init__(self,ready=True): self.ready=ready; self.calls=[]
    def prepare(self,p,*,touched_files,required_tests,system_version=None):
        self.calls.append((touched_files,required_tests,system_version))
        return {"report":{"ready_to_stage":self.ready,"reasons":[] if self.ready else ["blocked"]}}

catalog={"component_version":"0.43.0","recipes":[{"proposal_id":"harden_promotion_promotion_release_not_observed","touched_files":["zoeos_integration/promotion_history_advisor.py","tests/smoke_test_v0390.py"],"required_tests":["compile","smoke"]}]}
sealed=seal(catalog)
registry=VerifiedSealedRecipeRegistry(sealed)
proposal={"proposal_id":"harden_promotion_promotion_release_not_observed","executable":False}
pf=Preflight(True)
r=SealedCatalogPlannerPreflightBridge(Planner(proposal),pf,registry).prepare_next("0.43.0")
assert r["ready_to_stage"] is True and r["execution_authority"] is False
assert r["catalog_fingerprint"]==sealed["catalog_fingerprint"]
assert pf.calls[0][0]==["tests/smoke_test_v0390.py","zoeos_integration/promotion_history_advisor.py"]

tampered=json.loads(json.dumps(sealed)); tampered["recipes"][0]["required_tests"].append("browser_syntax")
try: VerifiedSealedRecipeRegistry(tampered); raise AssertionError
except SealedRecipeBridgeError as e: assert str(e)=="catalog_fingerprint_mismatch"
try: VerifiedSealedRecipeRegistry(catalog); raise AssertionError
except SealedRecipeBridgeError as e: assert str(e)=="catalog_fingerprint_missing"
try: SealedCatalogPlannerPreflightBridge(Planner(proposal),Preflight(),object()); raise AssertionError
except SealedRecipeBridgeError as e: assert str(e)=="verified_sealed_registry_required"
unknown=dict(proposal); unknown["proposal_id"]="unknown"
try: SealedCatalogPlannerPreflightBridge(Planner(unknown),Preflight(),registry).prepare_next(); raise AssertionError
except SealedRecipeBridgeError as e: assert str(e)=="no_sealed_recipe:unknown"
executable=dict(proposal); executable["executable"]=True
try: SealedCatalogPlannerPreflightBridge(Planner(executable),Preflight(),registry).prepare_next(); raise AssertionError
except SealedRecipeBridgeError as e: assert str(e)=="planner_proposal_must_be_advisory"
blocked=SealedCatalogPlannerPreflightBridge(Planner(proposal),Preflight(False),registry).prepare_next()
assert blocked["ready_to_stage"] is False
print(json.dumps({
 "sealed_catalog_builds_verified_registry":"pass",
 "planner_preflight_carries_catalog_fingerprint":"pass",
 "tampered_catalog_rejected":"pass",
 "unsealed_catalog_rejected":"pass",
 "plain_registry_rejected":"pass",
 "unknown_proposal_fails_closed":"pass",
 "executable_proposal_rejected":"pass",
 "preflight_remains_authoritative":"pass",
 "bridge_has_no_execution_authority":"pass"
},indent=2))
