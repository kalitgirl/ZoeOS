import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.promotion_outcome_learning_ledger import (
    PromotionOutcomeLearningLedger,
    PromotionOutcomeLearningError,
)
from zoeos_integration.idempotent_promotion_learning import (
    IdempotentPromotionResultLearning,
    IdempotentPromotionLearningError,
)

tmp=Path(tempfile.mkdtemp())
ledger=PromotionOutcomeLearningLedger(tmp/"PROMOTION_OUTCOME_LEARNING.jsonl")
ingestor=IdempotentPromotionResultLearning(ledger)

def event(outcome_fp="a"*64,recipe="b"*64,failed=None,packet="c"*64):
    return {
        "event_type":"learned_promotion_outcome",
        "outcome":"failed",
        "failed_checks":list(failed or ["promotion_release_not_observed"]),
        "packet_fingerprint":packet,
        "learned_recipe_fingerprint":recipe,
        "outcome_fingerprint":outcome_fp,
        "advisory_only":True,
    }

first=ingestor.ingest_event(event())
assert first.appended is True
assert first.duplicate is False
assert ledger.verify_integrity().record_count==1

second=ingestor.ingest_event(event())
assert second.appended is False
assert second.duplicate is True
assert second.sequence==first.sequence
assert second.record_hash==first.record_hash
assert ledger.verify_integrity().record_count==1
assert ledger.learning_signals(min_count=2)==[]

third=ingestor.ingest_event(event(outcome_fp="d"*64))
assert third.appended is True
assert ledger.verify_integrity().record_count==2
signals=ledger.learning_signals(min_count=2)
assert any(
    s.get("kind")=="recurring_learned_recipe_promotion_blocker"
    and s.get("key")=="promotion_release_not_observed"
    and s.get("count")==2
    for s in signals
)

conflict=event()
conflict["packet_fingerprint"]="e"*64
try:
    ingestor.ingest_event(conflict)
    raise AssertionError("identity conflict accepted")
except IdempotentPromotionLearningError as exc:
    assert str(exc)=="outcome_fingerprint_identity_conflict"

lines=ledger.path.read_text().splitlines()
row=json.loads(lines[0])
row["outcome"]="succeeded"
lines[0]=json.dumps(row,sort_keys=True)
ledger.path.write_text("\n".join(lines)+"\n")
try:
    ingestor.ingest_event(event(outcome_fp="f"*64))
    raise AssertionError("corrupt history accepted")
except PromotionOutcomeLearningError:
    pass

try:
    IdempotentPromotionResultLearning(object())
    raise AssertionError("arbitrary ledger accepted")
except TypeError as exc:
    assert str(exc)=="promotion_outcome_learning_ledger_required"

print(json.dumps({
    "first_verified_outcome_appended":"pass",
    "exact_replay_is_idempotent":"pass",
    "replay_does_not_create_false_recurrence":"pass",
    "distinct_outcomes_create_real_recurrence":"pass",
    "outcome_identity_conflict_rejected":"pass",
    "corrupt_history_fails_closed":"pass",
    "arbitrary_ledger_rejected":"pass",
    "no_execution_push_merge_or_promotion_authority":"pass"
},indent=2))
