import hashlib,json,sys,tempfile
from dataclasses import dataclass
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.distinct_recurrence_idempotent_learning import DistinctRecurrenceIdempotentLearningBridge,DistinctRecurrenceIdempotentLearningError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
@dataclass
class Verify: ok:bool; reasons:tuple=()
class ResultVerifier:
    @staticmethod
    def verify(r):
        r=dict(r or {}); exp=str(r.get('outcome_fingerprint') or ''); m=dict(r); m.pop('outcome_fingerprint',None); reasons=[]
        if len(exp)!=64 or hashlib.sha256(c(m)).hexdigest()!=exp: reasons.append('outcome_fingerprint_mismatch')
        statuses=[x.get('status') for x in r.get('check_results') or []]
        success=bool(statuses) and all(x=='passed' for x in statuses) and r.get('observed_ref_after')==r.get('expected_head_commit') and r.get('artifact_observed') is True and r.get('release_observed') is True
        if r.get('promotion_status')!=('succeeded' if success else 'failed'): reasons.append('promotion_status_false_claim')
        if r.get('claims_promoted') is not success: reasons.append('claims_promoted_false_claim')
        return Verify(not reasons,tuple(reasons))
@dataclass
class Ingested:
    appended:bool; duplicate:bool; sequence:int; record_hash:str; outcome_fingerprint:str; learned_recipe_fingerprint:str
class Ingestor:
    def __init__(self): self.rows=[]
    def ingest_event(self,e):
        for x in self.rows:
            if x['outcome_fingerprint']==e['outcome_fingerprint']:
                if any(x[k]!=e[k] for k in ('outcome','failed_checks','packet_fingerprint','learned_recipe_fingerprint')): raise ValueError('identity_conflict')
                return Ingested(False,True,x['sequence'],x['record_hash'],x['outcome_fingerprint'],x['learned_recipe_fingerprint'])
        row=dict(e); row['sequence']=len(self.rows)+1; row['record_hash']=hashlib.sha256(c(row)).hexdigest(); self.rows.append(row)
        return Ingested(True,False,row['sequence'],row['record_hash'],row['outcome_fingerprint'],row['learned_recipe_fingerprint'])

def result(fp='1'*64, *, release=False, count=2):
    r={'schema_version':1,'packet_fingerprint':'a'*64,'review_fingerprint':'b'*64,'request_fingerprint':'c'*64,'validation_result_fingerprint':'d'*64,
       'distinct_recurrence_provenance_bound':True,'distinct_recurrence_provenance_fingerprint':'e'*64,'learned_recipe_fingerprint':'f'*64,
       'distinct_outcome_count':count,'promoter_id':'trusted','expected_head_commit':'9'*40,'observed_ref_after':'9'*40,
       'required_promoter_checks':['check'],'check_results':[{'check_id':'check','status':'passed'}],
       'artifact_observed':True,'release_observed':release,'promotion_status':'succeeded' if release else 'failed','claims_promoted':bool(release),
       'merge_authority':False,'promotion_authority':False}
    r['outcome_fingerprint']=hashlib.sha256(c(r)).hexdigest() if fp is None else fp
    if fp is not None:
        r['component_version']=fp[0]
        r.pop('outcome_fingerprint',None); r['outcome_fingerprint']=hashlib.sha256(c(r)).hexdigest()
    return r

ing=Ingestor(); bridge=DistinctRecurrenceIdempotentLearningBridge(ResultVerifier,ing)
r=result(None,release=False)
a=bridge.ingest_verified_result(r); b=bridge.ingest_verified_result(r)
assert a.appended and not a.duplicate and not b.appended and b.duplicate
assert len(ing.rows)==1 and a.sequence==b.sequence and a.record_hash==b.record_hash
assert bridge.verify_receipt(a)==() and bridge.verify_receipt(b)==()
assert ing.rows[0]['failed_checks']==['promotion_release_not_observed']

r2=result(None,release=False); r2['component_version']='second'; r2.pop('outcome_fingerprint'); r2['outcome_fingerprint']=hashlib.sha256(c(r2)).hexdigest()
c2=bridge.ingest_verified_result(r2); assert c2.appended and len(ing.rows)==2

success=result(None,release=True); event=bridge.event_from_result(success); assert event['outcome']=='succeeded' and event['failed_checks']==[]

tam=dict(r); tam['learned_recipe_fingerprint']='0'*64
try: bridge.event_from_result(tam); raise AssertionError
except DistinctRecurrenceIdempotentLearningError as exc: assert 'unverified_distinct_recurrence_result' in str(exc)

low=result(None,release=False,count=1)
try: bridge.event_from_result(low); raise AssertionError
except DistinctRecurrenceIdempotentLearningError as exc: assert str(exc)=='minimum_distinct_recurrence_required'

changed=a.to_dict(); changed['distinct_outcome_count']=3
assert 'receipt_fingerprint_mismatch' in bridge.verify_receipt(changed)

auth=a.to_dict(); auth['merge_authority']=True; auth.pop('receipt_fingerprint'); auth['receipt_fingerprint']=hashlib.sha256(c(auth)).hexdigest()
assert 'merge_authority_must_be_false' in bridge.verify_receipt(auth)

raw=json.dumps(bridge.event_from_result(r)); assert 'promoter_id' not in raw and 'observed_ref_after' not in raw
print(json.dumps({'first_result_appended':'pass','exact_replay_idempotent':'pass','replay_does_not_inflate_ledger':'pass','distinct_result_appends':'pass','success_maps_cleanly':'pass','tampered_result_rejected':'pass','minimum_recurrence_enforced':'pass','receipt_tamper_detected':'pass','authority_escalation_rejected':'pass','privacy_minimised_event':'pass'},indent=2))
