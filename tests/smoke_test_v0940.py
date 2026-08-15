import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.proof_gated_promotion_outcome_planner import (
    ProofGatedPromotionOutcomePlanner,
)

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def proof(recipe="a"*64, outcomes=("1"*64,"2"*64)):
    p={
        "schema_version":1,
        "component_version":"0.93.0",
        "dedupe_contract":"outcome_fingerprint",
        "learned_recipe_fingerprint":recipe,
        "minimum_count":2,
        "unique_outcome_count":len(outcomes),
        "unique_outcome_fingerprints":list(outcomes),
        "source_receipt_fingerprints":["3"*64,"4"*64],
        "distinct_recurrence_provenance_fingerprint":"5"*64,
        "replayed_reports_count_as_new_evidence":False,
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    p["proof_fingerprint"]=hashlib.sha256(canonical(p)).hexdigest()
    return p

STATIC={
    "proposal_id":"static-safe",
    "score":80,
    "source":"static",
    "executable":False,
}
LEARNED={
    "proposal_id":"learned-hardening",
    "score":98,
    "source":"verified_deduped_promotion_outcome_learning",
    "learning_scope":"learned_recipe",
    "learned_recipe_fingerprint":"a"*64,
    "failure_key":"promotion_release_not_observed",
    "dedupe_contract":"outcome_fingerprint",
    "executable":False,
    "advisory_only":True,
    "blocked_by":[],
}

class Planner:
    def __init__(self,recommended,alternatives=()):
        self.recommended=dict(recommended)
        self.alternatives=[dict(x) for x in alternatives]
    def propose(self):
        return {
            "state":{"legacy_state":"preserved"},
            "recommended":dict(self.recommended),
            "alternatives":[dict(x) for x in self.alternatives],
        }

result=ProofGatedPromotionOutcomePlanner(
    Planner(LEARNED,[STATIC]),
    {"a"*64:proof()},
).propose()
assert result["recommended"]["proposal_id"]=="learned-hardening"
assert result["recommended"]["source"]=="verified_deduped_promotion_outcome_learning"
assert result["recommended"]["distinct_recurrence_proof_verified"] is True
assert result["recommended"]["distinct_recurrence_unique_outcome_count"]==2
assert result["recommended"]["executable"] is False
assert result["recommended"]["advisory_only"] is True
assert result["state"]["legacy_state"]=="preserved"
assert result["state"]["distinct_recurrence_proof_gate"]=="verified"

result=ProofGatedPromotionOutcomePlanner(
    Planner(LEARNED,[STATIC]),
    {},
).propose()
assert result["recommended"]["proposal_id"]=="static-safe"
assert result["state"]["distinct_recurrence_proof_gate"]=="blocked"
assert any(
    "distinct_recurrence_proof_required" in x.get("blocked_by",[])
    for x in result["alternatives"]
    if x.get("proposal_id")=="learned-hardening"
)

bad=proof(outcomes=("1"*64,))
result=ProofGatedPromotionOutcomePlanner(
    Planner(LEARNED,[STATIC]),
    {"a"*64:bad},
).propose()
assert result["recommended"]["proposal_id"]=="static-safe"
assert any(
    "distinct_recurrence_proof_insufficient_unique_outcomes"
    in x.get("blocked_by",[])
    for x in result["alternatives"]
    if x.get("proposal_id")=="learned-hardening"
)

tampered=proof()
tampered["unique_outcome_count"]=3
result=ProofGatedPromotionOutcomePlanner(
    Planner(LEARNED,[STATIC]),
    {"a"*64:tampered},
).propose()
assert result["recommended"]["proposal_id"]=="static-safe"
assert any(
    "distinct_recurrence_proof_proof_fingerprint_mismatch"
    in x.get("blocked_by",[])
    for x in result["alternatives"]
    if x.get("proposal_id")=="learned-hardening"
)

global_learned=dict(LEARNED)
global_learned["proposal_id"]="global-hardening"
global_learned["learning_scope"]="global"
global_learned.pop("learned_recipe_fingerprint")
result=ProofGatedPromotionOutcomePlanner(
    Planner(global_learned,[STATIC]),
    {},
).propose()
assert result["recommended"]["proposal_id"]=="static-safe"

control=dict(STATIC)
control["proposal_id"]="control-plane"
control["source"]="control_plane"
control["score"]=70
result=ProofGatedPromotionOutcomePlanner(
    Planner(control,[LEARNED]),
    {"a"*64:proof()},
).propose()
assert result["recommended"]["proposal_id"]=="control-plane"
assert result["state"]["distinct_recurrence_proof_gate"]=="not_applicable"

for key in (
    "proof_gate_execution_authority",
    "proof_gate_staging_authority",
    "proof_gate_push_authority",
    "proof_gate_merge_authority",
    "proof_gate_promotion_authority",
):
    assert result["state"][key] is False

print(json.dumps({
    "valid_proof_preserves_learned_recommendation":"pass",
    "downstream_source_contract_preserved":"pass",
    "missing_proof_demotes_learned_recommendation":"pass",
    "insufficient_unique_outcomes_rejected":"pass",
    "tampered_proof_rejected":"pass",
    "global_learned_advice_cannot_bypass_proof":"pass",
    "existing_non_learning_priority_preserved":"pass",
    "legacy_planner_state_preserved":"pass",
    "no_execution_staging_push_merge_or_promotion_authority":"pass"
},indent=2))
