from __future__ import annotations
from collections import Counter
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
SCHEMA_VERSION=1
GENESIS_HASH="GENESIS"
class ProvenancePromotionLearningError(RuntimeError): pass
@dataclass(frozen=True)
class ProvenancePromotionLearningVerification:
    ok:bool; record_count:int; bad_line:int|None=None; reason:str|None=None
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ProvenancePromotionLearningLedger:
    def __init__(self,path): self.path=Path(path)
    def _lines(self): return [] if not self.path.exists() else self.path.read_text().splitlines()
    def verify_integrity(self):
        prev=GENESIS_HASH; count=0
        for n,line in enumerate(self._lines(),1):
            if not line.strip(): return ProvenancePromotionLearningVerification(False,count,n,"blank_line")
            try:r=json.loads(line)
            except Exception:return ProvenancePromotionLearningVerification(False,count,n,"invalid_json")
            if r.get("schema_version")!=1:return ProvenancePromotionLearningVerification(False,count,n,"schema_version")
            if r.get("sequence")!=count+1:return ProvenancePromotionLearningVerification(False,count,n,"sequence")
            if r.get("previous_hash")!=prev:return ProvenancePromotionLearningVerification(False,count,n,"previous_hash")
            exp=r.get("record_hash")
            if not isinstance(exp,str) or len(exp)!=64:return ProvenancePromotionLearningVerification(False,count,n,"record_hash_missing")
            m=dict(r);m.pop("record_hash",None)
            if _sha(_canonical(m))!=exp:return ProvenancePromotionLearningVerification(False,count,n,"record_hash_mismatch")
            prev=exp;count+=1
        return ProvenancePromotionLearningVerification(True,count)
    def _require(self):
        v=self.verify_integrity()
        if not v.ok: raise ProvenancePromotionLearningError(f"promotion_learning_corrupt:line={v.bad_line}:reason={v.reason}")
        return v
    @staticmethod
    def _validated_event(e):
        e=dict(e or {})
        if e.get("event_type")!="trusted_promotion_outcome": raise ValueError("unsupported_event_type")
        if e.get("outcome") not in {"succeeded","failed"}: raise ValueError("invalid_outcome")
        if e.get("advisory_only") is not True: raise ValueError("advisory_only_required")
        failed=sorted(dict.fromkeys(str(x) for x in (e.get("failed_checks") or [])))
        if e["outcome"]=="succeeded" and failed: raise ValueError("successful_outcome_cannot_have_failed_checks")
        bound=e.get("recipe_provenance_bound") is True
        recipe=None
        if bound:
            recipe=str(e.get("recipe_fingerprint") or "")
            if len(recipe)!=64: raise ValueError("recipe_fingerprint_required")
        return e,failed,bound,recipe
    def append_event(self,event):
        e,failed,bound,recipe=self._validated_event(event); v=self._require(); lines=self._lines()
        prev=GENESIS_HASH if not lines else json.loads(lines[-1])["record_hash"]
        r={"schema_version":1,"sequence":v.record_count+1,"outcome":e["outcome"],"failed_checks":failed,"recipe_provenance_bound":bound,"recipe_fingerprint":recipe,"previous_hash":prev}
        r["record_hash"]=_sha(_canonical(r)); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open('a') as f:f.write(json.dumps(r,sort_keys=True)+'\n')
        return r
    def read(self): self._require(); return [json.loads(x) for x in self._lines() if x.strip()]
    def summarize(self):
        records=self.read(); outcomes=Counter(r["outcome"] for r in records); global_counts=Counter(); recipe_counts=Counter()
        for r in records:
            if r["outcome"]!="failed": continue
            for check in r.get("failed_checks") or []:
                global_counts[check]+=1
                if r.get("recipe_provenance_bound") is True and r.get("recipe_fingerprint"):
                    recipe_counts[(r["recipe_fingerprint"],check)]+=1
        return {"record_count":len(records),"outcome_counts":dict(sorted(outcomes.items())),"failed_check_counts":dict(sorted(global_counts.items())),"recipe_failed_check_counts":[{"recipe_fingerprint":recipe,"failed_check":check,"count":count} for (recipe,check),count in sorted(recipe_counts.items(),key=lambda i:(-i[1],i[0][0],i[0][1]))]}
    def learning_signals(self,min_count=2):
        s=self.summarize(); threshold=max(2,int(min_count)); out=[]
        for item in s["recipe_failed_check_counts"]:
            if item["count"]>=threshold: out.append({"kind":"recurring_recipe_promotion_blocker","recipe_fingerprint":item["recipe_fingerprint"],"key":item["failed_check"],"count":item["count"],"advisory_only":True})
        for check,count in sorted(s["failed_check_counts"].items(),key=lambda i:(-i[1],i[0])):
            if count>=threshold: out.append({"kind":"recurring_promotion_blocker","key":check,"count":count,"advisory_only":True})
        return out
