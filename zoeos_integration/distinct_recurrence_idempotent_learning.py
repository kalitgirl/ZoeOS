from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class DistinctRecurrenceIdempotentLearningError(ValueError):
    pass

@dataclass(frozen=True)
class DistinctRecurrenceLearningReceipt:
    appended:bool
    duplicate:bool
    sequence:int
    record_hash:str
    outcome_fingerprint:str
    distinct_recurrence_provenance_fingerprint:str
    learned_recipe_fingerprint:str
    distinct_outcome_count:int
    receipt_fingerprint:str
    execution_authority:bool=False
    push_authority:bool=False
    merge_authority:bool=False
    promotion_authority:bool=False
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class DistinctRecurrenceIdempotentLearningBridge:
    """Bridge verified v0.91 promotion results into the existing idempotent ledger.

    The bridge intentionally maps the richer v0.91 event to the established
    learned_promotion_outcome schema, then delegates deduplication and append
    semantics to the supplied v0.79-compatible ingestor. A separate sealed
    receipt preserves the distinct-recurrence provenance that the legacy ledger
    does not store directly.
    """

    def __init__(self,result_verifier,idempotent_ingestor):
        if not hasattr(result_verifier,'verify'):
            raise TypeError('promotion_result_verifier_required')
        if not hasattr(idempotent_ingestor,'ingest_event'):
            raise TypeError('idempotent_promotion_ingestor_required')
        self.result_verifier=result_verifier
        self.ingestor=idempotent_ingestor

    def event_from_result(self,result):
        r=dict(result or {})
        verification=self.result_verifier.verify(r)
        if not getattr(verification,'ok',False):
            reasons=getattr(verification,'reasons',())
            raise DistinctRecurrenceIdempotentLearningError(
                'unverified_distinct_recurrence_result:'+'|'.join(reasons)
            )
        if r.get('distinct_recurrence_provenance_bound') is not True:
            raise DistinctRecurrenceIdempotentLearningError('distinct_recurrence_provenance_required')
        provenance=str(r.get('distinct_recurrence_provenance_fingerprint') or '')
        recipe=str(r.get('learned_recipe_fingerprint') or '')
        outcome_fp=str(r.get('outcome_fingerprint') or '')
        count=int(r.get('distinct_outcome_count') or 0)
        if len(provenance)!=64: raise DistinctRecurrenceIdempotentLearningError('distinct_recurrence_provenance_fingerprint_required')
        if len(recipe)!=64: raise DistinctRecurrenceIdempotentLearningError('learned_recipe_fingerprint_required')
        if len(outcome_fp)!=64: raise DistinctRecurrenceIdempotentLearningError('outcome_fingerprint_required')
        if count<2: raise DistinctRecurrenceIdempotentLearningError('minimum_distinct_recurrence_required')

        failed=[str(x.get('check_id') or '') for x in (r.get('check_results') or []) if x.get('status')!='passed']
        if r.get('observed_ref_after')!=r.get('expected_head_commit'):
            failed.append('promotion_ref_mismatch')
        if r.get('artifact_observed') is not True:
            failed.append('promotion_artifact_not_observed')
        if r.get('release_observed') is not True:
            failed.append('promotion_release_not_observed')
        failed=sorted(dict.fromkeys(x for x in failed if x))
        if r.get('promotion_status')=='succeeded' and failed:
            raise DistinctRecurrenceIdempotentLearningError('successful_result_contains_failure_signal')
        return {
            'event_type':'learned_promotion_outcome',
            'outcome':r['promotion_status'],
            'failed_checks':failed,
            'packet_fingerprint':r['packet_fingerprint'],
            'learned_recipe_fingerprint':recipe,
            'outcome_fingerprint':outcome_fp,
            'advisory_only':True,
        }

    def ingest_verified_result(self,result):
        r=dict(result or {})
        event=self.event_from_result(r)
        ingested=self.ingestor.ingest_event(event)
        material={
            'appended':bool(ingested.appended),
            'duplicate':bool(ingested.duplicate),
            'sequence':int(ingested.sequence),
            'record_hash':str(ingested.record_hash),
            'outcome_fingerprint':str(ingested.outcome_fingerprint),
            'distinct_recurrence_provenance_fingerprint':str(r['distinct_recurrence_provenance_fingerprint']),
            'learned_recipe_fingerprint':str(ingested.learned_recipe_fingerprint),
            'distinct_outcome_count':int(r['distinct_outcome_count']),
            'execution_authority':False,
            'push_authority':False,
            'merge_authority':False,
            'promotion_authority':False,
        }
        receipt_fp=_sha(_c(material))
        return DistinctRecurrenceLearningReceipt(
            appended=material['appended'],duplicate=material['duplicate'],sequence=material['sequence'],
            record_hash=material['record_hash'],outcome_fingerprint=material['outcome_fingerprint'],
            distinct_recurrence_provenance_fingerprint=material['distinct_recurrence_provenance_fingerprint'],
            learned_recipe_fingerprint=material['learned_recipe_fingerprint'],distinct_outcome_count=material['distinct_outcome_count'],
            receipt_fingerprint=receipt_fp,
        )

    @staticmethod
    def verify_receipt(receipt):
        r=dict(receipt.to_dict() if hasattr(receipt,'to_dict') else receipt or {})
        reasons=[]
        expected=str(r.pop('receipt_fingerprint','') or '')
        if len(expected)!=64: reasons.append('receipt_fingerprint_missing')
        elif _sha(_c(r))!=expected: reasons.append('receipt_fingerprint_mismatch')
        if r.get('appended') is r.get('duplicate'): reasons.append('append_duplicate_state_invalid')
        if len(str(r.get('record_hash') or ''))!=64: reasons.append('record_hash_required')
        if len(str(r.get('outcome_fingerprint') or ''))!=64: reasons.append('outcome_fingerprint_required')
        if len(str(r.get('distinct_recurrence_provenance_fingerprint') or ''))!=64: reasons.append('distinct_recurrence_provenance_fingerprint_required')
        if len(str(r.get('learned_recipe_fingerprint') or ''))!=64: reasons.append('learned_recipe_fingerprint_required')
        if int(r.get('distinct_outcome_count') or 0)<2: reasons.append('minimum_distinct_recurrence_required')
        for k in ('execution_authority','push_authority','merge_authority','promotion_authority'):
            if r.get(k) is not False: reasons.append(k+'_must_be_false')
        return tuple(dict.fromkeys(reasons))
