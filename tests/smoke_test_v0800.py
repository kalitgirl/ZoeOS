import json,sys,tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.promotion_outcome_learning_ledger import (
    PromotionOutcomeLearningLedger,
)
from zoeos_integration.idempotent_promotion_learning import (
    IdempotentPromotionResultLearning,
)
from zoeos_integration.deduped_promotion_outcome_planner import (
    DedupedPromotionOutcomePlanner,
)

class Base:
    def __init__(self,source="static",score=80):
        self.p={
            "proposal_id":"base",
            "title":"base",
            "reason":"base",
            "risk":"low",
            "success_condition":"base",
            "required_inputs":[],
            "blocked_by":[],
            "score":score,
            "source":source,
            "executable":False,
        }
    def propose(self):
        return {"state":{},"recommended":dict(self.p),"alternatives":[]}

def event(fp):
    return {
        "event_type":"learned_promotion_outcome",
        "outcome":"failed",
        "failed_checks":["promotion_release_not_observed"],
        "packet_fingerprint":"b"*64,
        "learned_recipe_fingerprint":"a"*64,
        "outcome_fingerprint":fp,
        "advisory_only":True,
    }

path=Path(tempfile.mkdtemp())/"PROMOTION_OUTCOME_LEARNING.jsonl"
ledger=PromotionOutcomeLearningLedger(path)
ingest=IdempotentPromotionResultLearning(ledger)

ingest.ingest_event(event("1"*64))
ingest.ingest_event(event("1"*64))
assert ledger.verify_integrity().record_count==1

r=DedupedPromotionOutcomePlanner(Base(),ledger).propose()
assert r["recommended"]["proposal_id"]=="base"

ingest.ingest_event(event("2"*64))
assert ledger.verify_integrity().record_count==2
r=DedupedPromotionOutcomePlanner(Base(),ledger).propose()
assert r["recommended"]["source"]=="verified_deduped_promotion_outcome_learning"
assert r["recommended"]["dedupe_contract"]=="outcome_fingerprint"
assert r["recommended"]["executable"] is False
assert r["recommended"]["advisory_only"] is True

r=DedupedPromotionOutcomePlanner(Base("control_plane",70),ledger).propose()
assert r["recommended"]["source"]=="control_plane"
assert any(x.get("source")=="verified_deduped_promotion_outcome_learning" for x in r["alternatives"])

lines=path.read_text().splitlines()
row=json.loads(lines[0]); row["outcome"]="succeeded"
lines[0]=json.dumps(row,sort_keys=True)
path.write_text("\\n".join(lines)+"\\n")
r=DedupedPromotionOutcomePlanner(Base(),ledger).propose()
assert r["recommended"]["proposal_id"]=="base"
assert r["state"]["promotion_outcome_learning_status"]=="corrupt"

print(json.dumps({
    "replayed_failure_does_not_trigger_recurrence":"pass",
    "distinct_failures_trigger_real_recurrence":"pass",
    "learned_proposals_non_executable":"pass",
    "existing_non_static_priority_preserved":"pass",
    "dedupe_contract_exposed":"pass",
    "corrupt_history_ignored":"pass",
    "no_execution_push_merge_or_promotion_authority":"pass"
},indent=2))
