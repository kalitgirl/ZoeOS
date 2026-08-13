import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_promotion_learning import ProvenancePromotionLearningLedger,ProvenancePromotionLearningError
path=Path(tempfile.mkdtemp())/'PROMOTION_LEARNING.jsonl'; ledger=ProvenancePromotionLearningLedger(path)
a='a'*64;b='b'*64
def event(outcome,failed=(),recipe=None):
    e={"event_type":"trusted_promotion_outcome","outcome":outcome,"failed_checks":list(failed),"advisory_only":True}
    if recipe is not None:e.update({"recipe_provenance_bound":True,"recipe_fingerprint":recipe})
    return e
ledger.append_event(event('succeeded'))
ledger.append_event(event('failed',['promotion_release_not_observed'],a))
ledger.append_event(event('failed',['promotion_release_not_observed'],a))
ledger.append_event(event('failed',['promotion_ref_mismatch'],b))
assert ledger.verify_integrity().ok and ledger.verify_integrity().record_count==4
s=ledger.summarize();assert s['failed_check_counts']['promotion_release_not_observed']==2
signals=ledger.learning_signals(2)
assert {"kind":"recurring_recipe_promotion_blocker","recipe_fingerprint":a,"key":"promotion_release_not_observed","count":2,"advisory_only":True} in signals
assert {"kind":"recurring_promotion_blocker","key":"promotion_release_not_observed","count":2,"advisory_only":True} in signals
assert not any(x.get('kind')=='recurring_recipe_promotion_blocker' and x.get('recipe_fingerprint')==b for x in signals)
try: ledger.append_event(event('succeeded',['fake'],a)); raise AssertionError
except ValueError as e: assert str(e)=='successful_outcome_cannot_have_failed_checks'
bad=event('failed',['x']);bad['recipe_provenance_bound']=True
try: ledger.append_event(bad); raise AssertionError
except ValueError as e: assert str(e)=='recipe_fingerprint_required'
raw=path.read_text()
for forbidden in ('promoter_id','artifact_name','artifact_sha256','runner_id','packet_fingerprint','TOP_SECRET_PROJECT_CONTENT'): assert forbidden not in raw
lines=path.read_text().splitlines();first=json.loads(lines[0]);first['outcome']='failed';lines[0]=json.dumps(first,sort_keys=True);path.write_text('\n'.join(lines)+'\n')
corrupt=ProvenancePromotionLearningLedger(path);v=corrupt.verify_integrity();assert not v.ok and v.reason=='record_hash_mismatch'
for action in (corrupt.read,lambda:corrupt.append_event(event('failed',['x'],a))):
    try: action(); raise AssertionError
    except ProvenancePromotionLearningError: pass
print(json.dumps({"hash_chained_learning_integrity":"pass","global_blocker_counts_preserved":"pass","recipe_specific_blocker_counts_added":"pass","recipe_specific_learning_signal":"pass","no_cross_recipe_false_recurrence":"pass","success_cannot_smuggle_blocker":"pass","bound_event_requires_recipe_fingerprint":"pass","privacy_minimised_storage":"pass","tamper_detection":"pass","corrupt_ledger_fails_closed":"pass"},indent=2))
