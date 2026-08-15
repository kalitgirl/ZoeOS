from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .ci_validation_learning_record import CIValidationLearningRecord
class BoundedCIValidationLearningLedgerError(ValueError): pass
@dataclass(frozen=True)
class IngestReceipt:
    appended:bool; duplicate:bool; sequence:int; dedupe_key:str; learning_record_fingerprint:str; ledger_size:int; capacity:int; receipt_fingerprint:str
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _s(v): return hashlib.sha256(v).hexdigest()
class BoundedCIValidationLearningLedger:
    def __init__(self,*,capacity=128):
        self.capacity=int(capacity)
        if self.capacity<2 or self.capacity>4096: raise BoundedCIValidationLearningLedgerError("capacity_must_be_between_2_and_4096")
        self._records={}; self._order=[]
    def _receipt(self,appended,duplicate,sequence,key,fp):
        x={"appended":bool(appended),"duplicate":bool(duplicate),"sequence":int(sequence),"dedupe_key":key,"learning_record_fingerprint":fp,"ledger_size":len(self._records),"capacity":self.capacity}; x["receipt_fingerprint"]=_s(_c(x)); return IngestReceipt(**x)
    def ingest(self,record):
        r=dict(record or {}); v=CIValidationLearningRecord.verify(r)
        if not v.ok: raise BoundedCIValidationLearningLedgerError("|".join(v.reasons))
        key=str(r["dedupe_key"]); fp=str(r["learning_record_fingerprint"])
        if key in self._records:
            if self._records[key]["learning_record_fingerprint"]!=fp: raise BoundedCIValidationLearningLedgerError("dedupe_identity_conflict")
            return self._receipt(False,True,self._order.index(key)+1,key,fp)
        if len(self._records)>=self.capacity: raise BoundedCIValidationLearningLedgerError("ledger_capacity_reached")
        self._records[key]=r; self._order.append(key); return self._receipt(True,False,len(self._order),key,fp)
    def summary(self,*,recurrence_threshold=2):
        threshold=max(2,int(recurrence_threshold)); lessons={}; failed={}
        for key in self._order:
            r=self._records[key]; lesson=str(r["lesson_key"]); b=lessons.setdefault(lesson,{"lesson_key":lesson,"outcome":r["outcome"],"distinct_run_count":0,"head_shas":set(),"latest_recommended_next_safe_action":r["recommended_next_safe_action"]}); b["distinct_run_count"]+=1; b["head_shas"].add(str(r["head_sha"])); b["latest_recommended_next_safe_action"]=r["recommended_next_safe_action"]; step=str(r.get("failed_step") or ""); failed[step]=failed.get(step,0)+1 if step else failed.get(step,0)
        items=[{"lesson_key":b["lesson_key"],"outcome":b["outcome"],"distinct_run_count":b["distinct_run_count"],"head_shas":sorted(b["head_shas"]),"latest_recommended_next_safe_action":b["latest_recommended_next_safe_action"]} for b in lessons.values()]
        recurring=sorted([dict(x) for x in items if x["outcome"]=="ci_validation_failure" and x["distinct_run_count"]>=threshold],key=lambda x:(-x["distinct_run_count"],x["lesson_key"]))
        out={"schema_version":1,"capacity":self.capacity,"unique_record_count":len(self._records),"remaining_capacity":self.capacity-len(self._records),"dedupe_contract":"dedupe_key","eviction_policy":"none_fail_closed_at_capacity","replays_increase_recurrence":False,"recurrence_threshold":threshold,"lessons":sorted(items,key=lambda x:x["lesson_key"]),"recurring_failure_lessons":recurring,"failed_step_counts":dict(sorted((k,v) for k,v in failed.items() if k)),"next_safe_actions_are_advisory_only":True,"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; out["summary_fingerprint"]=_s(_c(out)); return out
    def export_state(self):
        s={"schema_version":1,"capacity":self.capacity,"order":list(self._order),"records":[self._records[k] for k in self._order],"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; s["state_fingerprint"]=_s(_c(s)); return s
    @classmethod
    def restore(cls,state):
        s=dict(state or {}); fp=str(s.get("state_fingerprint") or ""); m=dict(s); m.pop("state_fingerprint",None)
        if len(fp)!=64 or _s(_c(m))!=fp: raise BoundedCIValidationLearningLedgerError("state_fingerprint_mismatch")
        for k in ("commands_executed_by_component","files_modified_by_component","github_writes_performed_by_component","execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if s.get(k) is not False: raise BoundedCIValidationLearningLedgerError(k+"_must_be_false")
        x=cls(capacity=int(s["capacity"])); [x.ingest(r) for r in s.get("records") or []]
        if list(s.get("order") or [])!=x._order: raise BoundedCIValidationLearningLedgerError("state_order_mismatch")
        return x
