import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.distinct_recurrence_proof import DistinctRecurrenceProof
from zoeos_integration.proof_gated_promotion_outcome_planner import ProofGatedPromotionOutcomePlanner
from zoeos_integration.deduped_outcome_recipe_binder import ReviewedDedupedOutcomeRecipeBindingRegistry
from zoeos_integration.proof_bound_deduped_outcome_recipe_binder import (
    ProofBoundDedupedOutcomeRecipePlanner,
    ProofBoundRecipeBindingError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

RECIPE="a"*64
STATIC={
    "proposal_id":"static-safe","score":80,"source":"static","executable":False
}
LEARNED={
    "proposal_id":"learned-hardening",
    "score":98,
    "source":"verified_deduped_promotion_outcome_learning",
    "learning_scope":"learned_recipe",
    "learned_recipe_fingerprint":RECIPE,
    "failure_key":"promotion_release_not_observed",
    "dedupe_contract":"outcome_fingerprint",
    "executable":False,
    "advisory_only":True,
    "blocked_by":[],
}
def proof():
    p={
        "schema_version":1,
        "component_version":"0.93.0",
        "dedupe_contract":"outcome_fingerprint",
        "learned_recipe_fingerprint":RECIPE,
        "minimum_count":2,
        "unique_outcome_count":2,
        "unique_outcome_fingerprints":["1"*64,"2"*64],
        "source_receipt_fingerprints":["3"*64,"4"*64],
        "distinct_recurrence_provenance_fingerprint":"5"*64,
        "replayed_reports_count_as_new_evidence":False,
        "execution_authority":False,"staging_authority":False,
        "push_authority":False,"merge_authority":False,
        "promotion_authority":False,
    }
    p["proof_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p
class Base:
    def propose(self):
        return {"state":{"legacy":"kept"},"recommended":dict(LEARNED),"alternatives":[dict(STATIC)]}
class Sealed:
    def get(self,pid):
        return {"proposal_id":pid} if pid=="sealed-regression" else None

gated=ProofGatedPromotionOutcomePlanner(Base(),{RECIPE:proof()})
learned=gated.propose()["recommended"]
assert learned["distinct_recurrence_proof_verified"] is True

bindings=ReviewedDedupedOutcomeRecipeBindingRegistry([{
    "learned_proposal_id":"learned-hardening",
    "learned_recipe_fingerprint":RECIPE,
    "failure_key":"promotion_release_not_observed",
    "sealed_recipe_proposal_id":"sealed-regression",
}])
result=ProofBoundDedupedOutcomeRecipePlanner(gated,bindings,Sealed()).propose()
rec=result["recommended"]

assert rec["proposal_id"]=="sealed-regression"
assert rec["reviewed_deduped_outcome_binding_applied"] is True
assert rec["proof_bound_reviewed_recipe_binding"] is True
assert rec["distinct_recurrence_proof_bound_to_reviewed_recipe"] is True
assert rec["distinct_recurrence_proof_fingerprint"]==proof()["proof_fingerprint"]
assert rec["distinct_recurrence_provenance_fingerprint"]=="5"*64
assert rec["distinct_recurrence_unique_outcome_count"]==2
assert rec["executable"] is False
assert rec["advisory_only"] is True
assert result["state"]["legacy"]=="kept"

class Ungated:
    def propose(self):
        return {"state":{},"recommended":dict(LEARNED),"alternatives":[dict(STATIC)]}
try:
    ProofBoundDedupedOutcomeRecipePlanner(Ungated(),bindings,Sealed()).propose()
    raise AssertionError("ungated learned proposal accepted")
except ProofBoundRecipeBindingError as exc:
    assert "distinct_recurrence_proof_verified_required" in str(exc)

class Insufficient:
    def propose(self):
        p=dict(LEARNED)
        p.update({
            "distinct_recurrence_proof_verified":True,
            "distinct_recurrence_proof_fingerprint":"6"*64,
            "distinct_recurrence_provenance_fingerprint":"5"*64,
            "distinct_recurrence_unique_outcome_count":1,
        })
        return {"state":{},"recommended":p,"alternatives":[dict(STATIC)]}
try:
    ProofBoundDedupedOutcomeRecipePlanner(Insufficient(),bindings,Sealed()).propose()
    raise AssertionError("insufficient recurrence accepted")
except ProofBoundRecipeBindingError as exc:
    assert "minimum_distinct_recurrence_required" in str(exc)

class Control:
    def propose(self):
        return {"state":{"x":1},"recommended":{"proposal_id":"control","source":"control_plane","score":70,"executable":False},"alternatives":[]}
control=ProofBoundDedupedOutcomeRecipePlanner(Control(),bindings,Sealed()).propose()
assert control["recommended"]["proposal_id"]=="control"
assert control["state"]=={"x":1}

try:
    ProofBoundDedupedOutcomeRecipePlanner(gated,bindings,type("Missing",(object,),{"get":lambda self,pid:None})()).propose()
    raise AssertionError("missing sealed target accepted")
except Exception as exc:
    assert "sealed_recipe_missing" in str(exc)

for key in (
    "proof_bound_execution_authority","proof_bound_staging_authority",
    "proof_bound_push_authority","proof_bound_merge_authority",
    "proof_bound_promotion_authority",
):
    assert result["state"][key] is False

print(json.dumps({
    "verified_proof_survives_reviewed_binding":"pass",
    "proof_fingerprint_preserved":"pass",
    "provenance_fingerprint_preserved":"pass",
    "unique_outcome_count_preserved":"pass",
    "ungated_learned_proposal_rejected":"pass",
    "insufficient_recurrence_rejected":"pass",
    "existing_non_learning_behavior_preserved":"pass",
    "existing_sealed_target_rule_preserved":"pass",
    "legacy_state_preserved":"pass",
    "no_execution_staging_push_merge_or_promotion_authority":"pass"
},indent=2))
