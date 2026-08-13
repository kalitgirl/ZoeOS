import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.provenance_promotion_learning import (
    ProvenancePromotionLearningLedger,
)
from zoeos_integration.recipe_learning_planner_bridge import (
    RecipePromotionLearningPlannerBridge,
)

class BasePlanner:
    def __init__(self,recommended,alternatives=None):
        self.recommended=dict(recommended)
        self.alternatives=list(alternatives or [])

    def propose(self):
        return {
            "state":{"control_files_ok":True},
            "recommended":dict(self.recommended),
            "alternatives":[dict(x) for x in self.alternatives],
        }

def proposal(pid,score,source):
    return {
        "proposal_id":pid,
        "title":pid,
        "reason":"test",
        "risk":"low",
        "success_condition":"passes",
        "required_inputs":[],
        "blocked_by":[],
        "score":score,
        "executable":False,
        "source":source,
    }

tmp=Path(tempfile.mkdtemp())
path=tmp/"PROMOTION_LEARNING.jsonl"
ledger=ProvenancePromotionLearningLedger(path)
recipe_a="a"*64
recipe_b="b"*64

def event(outcome,failed=(),recipe=None):
    e={
        "event_type":"trusted_promotion_outcome",
        "outcome":outcome,
        "failed_checks":list(failed),
        "advisory_only":True,
    }
    if recipe:
        e["recipe_provenance_bound"]=True
        e["recipe_fingerprint"]=recipe
    return e

ledger.append_event(event("failed",["promotion_release_not_observed"],recipe_a))
ledger.append_event(event("failed",["promotion_release_not_observed"],recipe_a))
ledger.append_event(event("failed",["promotion_ref_mismatch"],recipe_b))
ledger.append_event(event("failed",["promotion_ref_mismatch"],recipe_b))

base=BasePlanner(proposal("static_safe_step",80,"static"))
result=RecipePromotionLearningPlannerBridge(base,ledger).propose()
assert result["recommended"]["source"]=="verified_recipe_promotion_learning"
assert result["recommended"]["recipe_fingerprint"]==recipe_a
assert result["recommended"]["executable"] is False
assert result["recommended"]["advisory_only"] is True
assert result["state"]["recipe_promotion_learning_status"]=="verified"
assert result["state"]["recipe_promotion_learning_recipe_signal_count"]==2

for source in (
    "control_plane",
    "release_validation_history",
    "verified_execution_learning",
    "verified_preflight_learning",
    "verified_promotion_history",
):
    base=BasePlanner(proposal("existing",70,source))
    result=RecipePromotionLearningPlannerBridge(base,ledger).propose()
    assert result["recommended"]["proposal_id"]=="existing"
    assert any(
        x.get("source")=="verified_recipe_promotion_learning"
        for x in result["alternatives"]
    )

base=BasePlanner(proposal("static_safe_step",80,"static"))
result=RecipePromotionLearningPlannerBridge(base,ledger).propose()
learned=[result["recommended"],*result["alternatives"]]
keys=[
    (x.get("source"),x.get("failure_key"))
    for x in learned
    if x.get("source") in {
        "verified_recipe_promotion_learning",
        "verified_promotion_learning",
    }
]
assert ("verified_promotion_learning","promotion_release_not_observed") not in keys
assert ("verified_promotion_learning","promotion_ref_mismatch") not in keys

recipe_proposals=[
    x for x in learned
    if x.get("source")=="verified_recipe_promotion_learning"
]
assert {x["recipe_fingerprint"] for x in recipe_proposals}=={recipe_a,recipe_b}

fresh=ProvenancePromotionLearningLedger(tmp/"FRESH.jsonl")
fresh.append_event(event("failed",["one_off"],recipe_a))
base=BasePlanner(proposal("static_safe_step",80,"static"))
result=RecipePromotionLearningPlannerBridge(base,fresh).propose()
assert result["recommended"]["proposal_id"]=="static_safe_step"

lines=path.read_text().splitlines()
first=json.loads(lines[0]); first["outcome"]="succeeded"
lines[0]=json.dumps(first,sort_keys=True)
path.write_text("\n".join(lines)+"\n")
corrupt=ProvenancePromotionLearningLedger(path)
base=BasePlanner(proposal("static_safe_step",80,"static"))
result=RecipePromotionLearningPlannerBridge(base,corrupt).propose()
assert result["recommended"]["proposal_id"]=="static_safe_step"
assert result["state"]["recipe_promotion_learning_status"]=="corrupt"
assert "record_hash_mismatch" in result["state"]["recipe_promotion_learning_error"]

try:
    RecipePromotionLearningPlannerBridge(base,object())
    raise AssertionError("arbitrary learning source accepted")
except TypeError as exc:
    assert str(exc)=="provenance_promotion_learning_ledger_required"

print(json.dumps({
    "recipe_specific_learning_can_replace_static_fallback":"pass",
    "learned_proposals_forced_non_executable":"pass",
    "existing_non_static_priority_preserved":"pass",
    "generic_duplicate_advice_suppressed":"pass",
    "recipe_specific_records_remain_distinct":"pass",
    "one_off_failure_does_not_change_planner":"pass",
    "corrupt_learning_is_ignored":"pass",
    "arbitrary_learning_source_rejected":"pass"
},indent=2))
