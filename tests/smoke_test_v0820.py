import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.deduped_outcome_recipe_preflight import DedupedOutcomeRecipePreflight,DedupedOutcomeRecipePreflightError

class Planner:
    def __init__(self,p): self.p=dict(p)
    def propose(self): return {"state":{},"recommended":dict(self.p),"alternatives":[]}
class Registry:
    def __init__(self,recipe): self.recipe=recipe
    def get(self,pid): return dict(self.recipe) if self.recipe and pid==self.recipe["proposal_id"] else None
class Preflight:
    def __init__(self,ready=True): self.ready=ready; self.calls=[]
    def prepare(self,p,*,touched_files,required_tests,system_version=None):
        self.calls.append((list(touched_files),list(required_tests),system_version))
        return {"report":{"ready_to_stage":self.ready,"reasons":[] if self.ready else ["guard_block"]}}

proposal={
 "proposal_id":"sealed-1","original_learned_proposal_id":"learned-1",
 "source":"verified_deduped_outcome_learning_reviewed_binding",
 "reviewed_deduped_outcome_binding_applied":True,
 "reviewed_deduped_outcome_binding_recipe_fingerprint":"a"*64,
 "reviewed_deduped_outcome_binding_failure_key":"promotion_release_not_observed",
 "dedupe_contract":"outcome_fingerprint","executable":False,"advisory_only":True}
recipe={"proposal_id":"sealed-1","touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"]}
pf=Preflight(True)
r=DedupedOutcomeRecipePreflight(Planner(proposal),Registry(recipe),pf).prepare_next(system_version="0.82.0")
assert r["ready_to_stage"] is True and r["dedupe_contract"]=="outcome_fingerprint"
assert r["execution_authority"] is False and r["promotion_authority"] is False
assert pf.calls[0]==(["tests/x.py","zoeos_integration/x.py"],["compile","smoke"],"0.82.0")
blocked=DedupedOutcomeRecipePreflight(Planner(proposal),Registry(recipe),Preflight(False)).prepare_next()
assert blocked["ready_to_stage"] is False and blocked["preflight"]["report"]["reasons"]==["guard_block"]
for mut,reason in [
 ({"dedupe_contract":"none"},"outcome_fingerprint_dedupe_contract_required"),
 ({"reviewed_deduped_outcome_binding_applied":False},"reviewed_deduped_outcome_binding_marker_required"),
 ({"source":"verified_deduped_promotion_outcome_learning"},"reviewed_deduped_outcome_binding_required"),
 ({"executable":True},"proposal_must_remain_advisory")]:
    p=dict(proposal);p.update(mut)
    try: DedupedOutcomeRecipePreflight(Planner(p),Registry(recipe),Preflight()).prepare_next(); raise AssertionError
    except DedupedOutcomeRecipePreflightError as e: assert str(e)==reason
try: DedupedOutcomeRecipePreflight(Planner(proposal),Registry(None),Preflight()).prepare_next(); raise AssertionError
except DedupedOutcomeRecipePreflightError as e: assert str(e)=="sealed_recipe_missing:sealed-1"
print(json.dumps({
 "deduped_reviewed_binding_prepares_preflight":"pass",
 "sealed_recipe_scope_and_tests_authoritative":"pass",
 "preflight_readiness_remains_authoritative":"pass",
 "dedupe_contract_required":"pass",
 "unreviewed_or_unbound_advice_rejected":"pass",
 "missing_sealed_target_rejected":"pass",
 "no_execution_staging_push_merge_or_promotion_authority":"pass"},indent=2))
