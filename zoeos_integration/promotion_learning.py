from __future__ import annotations
from collections import Counter
from dataclasses import dataclass,asdict
from pathlib import Path
from threading import RLock
import hashlib,json
SCHEMA_VERSION=1
GENESIS_HASH="GENESIS"
class PromotionLearningIntegrityError(RuntimeError): pass
@dataclass(frozen=True)
class PromotionLearningVerification:
    ok:bool; record_count:int; bad_line:int|None=None; reason:str|None=None
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _hash(v): return hashlib.sha256(_canonical(v)).hexdigest()
class PromotionOutcomeLearningLedger:
    def __init__(self,path): self.path=Path(path); self._lock=RLock()
    def _lines(self): return [] if not self.path.exists() else self.path.read_text().splitlines()
    def verify_integrity(self):
        with self._lock:
            prev=GENESIS_HASH; count=0
            for n,line in enumerate(self._lines(),1):
                if not line.strip(): return PromotionLearningVerification(False,count,n,"blank_line")
                try: r=json.loads(line)
                except Exception: return PromotionLearningVerification(False,count,n,"invalid_json")
                if r.get("schema_version")!=SCHEMA_VERSION:return PromotionLearningVerification(False,count,n,"schema_version")
                if r.get("sequence")!=count+1:return PromotionLearningVerification(False,count,n,"sequence")
                if r.get("previous_hash")!=prev:return PromotionLearningVerification(False,count,n,"previous_hash")
                exp=r.get("record_hash")
                if not isinstance(exp,str):return PromotionLearningVerification(False,count,n,"record_hash_missing")
                m=dict(r); m.pop("record_hash",None)
                if _hash(m)!=exp:return PromotionLearningVerification(False,count,n,"record_hash_mismatch")
                prev=exp; count+=1
            return PromotionLearningVerification(True,count)
    def _require_integrity(self):
        v=self.verify_integrity()
        if not v.ok: raise PromotionLearningIntegrityError(f"promotion_learning_corrupt:line={v.bad_line}:reason={v.reason}")
        return v
    @staticmethod
    def _validate_event(e):
        e=dict(e or {})
        if e.get("event_type")!="trusted_promotion_outcome":raise ValueError("unsupported_event_type")
        if e.get("outcome") not in {"succeeded","failed"}:raise ValueError("invalid_outcome")
        if e.get("advisory_only") is not True:raise ValueError("advisory_only_required")
        if len(str(e.get("outcome_fingerprint") or ""))!=64:raise ValueError("outcome_fingerprint_required")
        if len(str(e.get("packet_fingerprint") or ""))!=64:raise ValueError("packet_fingerprint_required")
        return e
    def append_event(self,event):
        with self._lock:
            e=self._validate_event(event); v=self._require_integrity(); lines=self._lines()
            prev=GENESIS_HASH if not lines else json.loads(lines[-1])["record_hash"]
            failed=sorted(dict.fromkeys(str(x) for x in (e.get("failed_checks") or [])))
            if e["outcome"]=="succeeded" and failed:raise ValueError("successful_outcome_cannot_have_failed_checks")
            r={"schema_version":SCHEMA_VERSION,"sequence":v.record_count+1,"outcome":e["outcome"],"failed_checks":failed,
               "packet_fingerprint":e["packet_fingerprint"],"outcome_fingerprint":e["outcome_fingerprint"],"previous_hash":prev}
            r["record_hash"]=_hash(r)
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with self.path.open("a",encoding="utf-8") as f:f.write(json.dumps(r,sort_keys=True)+"\n")
            return r
    __call__=append_event
    def read(self):
        self._require_integrity(); return [json.loads(x) for x in self._lines() if x.strip()]
    def summarize(self):
        rec=self.read(); oc=Counter(r["outcome"] for r in rec); fc=Counter()
        for r in rec:
            if r["outcome"]=="failed":fc.update(r.get("failed_checks") or [])
        return {"record_count":len(rec),"outcome_counts":dict(sorted(oc.items())),"failed_check_counts":dict(sorted(fc.items()))}
    def learning_signals(self,min_count=2):
        s=self.summarize(); t=max(2,int(min_count))
        return [{"kind":"recurring_promotion_blocker","key":k,"count":c,"advisory_only":True}
                for k,c in sorted(s["failed_check_counts"].items(),key=lambda i:(-i[1],i[0])) if c>=t]
