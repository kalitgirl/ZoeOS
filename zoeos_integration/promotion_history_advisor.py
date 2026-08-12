from __future__ import annotations
from collections import Counter
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,re

GENESIS="GENESIS"
SCHEMA_VERSION=1

class PromotionHistoryIntegrityError(RuntimeError): pass

@dataclass(frozen=True)
class PromotionHistoryVerification:
    ok:bool
    record_count:int
    bad_line:int|None=None
    reason:str|None=None
    def to_dict(self): return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

def _hash(v):
    return hashlib.sha256(_canonical(v)).hexdigest()

def _safe_id(v):
    return re.sub(r"[^a-z0-9]+","_",str(v).lower()).strip("_")[:80] or "unknown"

class PromotionHistoryAdvisor:
    """Tamper-evident advisory history of verified promotion outcomes."""
    def __init__(self,path):
        self.path=Path(path)

    def _lines(self):
        return [] if not self.path.exists() else self.path.read_text(encoding="utf-8").splitlines()

    def verify_integrity(self):
        previous=GENESIS
        count=0
        for line_no,line in enumerate(self._lines(),1):
            if not line.strip():
                return PromotionHistoryVerification(False,count,line_no,"blank_line")
            try: record=json.loads(line)
            except Exception:
                return PromotionHistoryVerification(False,count,line_no,"invalid_json")
            if record.get("schema_version")!=SCHEMA_VERSION:
                return PromotionHistoryVerification(False,count,line_no,"schema_version")
            if record.get("sequence")!=count+1:
                return PromotionHistoryVerification(False,count,line_no,"sequence")
            if record.get("previous_hash")!=previous:
                return PromotionHistoryVerification(False,count,line_no,"previous_hash")
            expected=record.get("record_hash")
            if not isinstance(expected,str):
                return PromotionHistoryVerification(False,count,line_no,"record_hash_missing")
            material=dict(record);material.pop("record_hash",None)
            if _hash(material)!=expected:
                return PromotionHistoryVerification(False,count,line_no,"record_hash_mismatch")
            previous=expected
            count+=1
        return PromotionHistoryVerification(True,count)

    def _require(self):
        verification=self.verify_integrity()
        if not verification.ok:
            raise PromotionHistoryIntegrityError(
                f"promotion_history_corrupt:line={verification.bad_line}:reason={verification.reason}"
            )
        return verification

    def append_verified_event(self,event):
        event=dict(event or {})
        if event.get("event_type")!="trusted_promotion_outcome":
            raise ValueError("unsupported_event_type")
        if event.get("outcome") not in {"succeeded","failed"}:
            raise ValueError("invalid_outcome")
        if event.get("advisory_only") is not True:
            raise ValueError("advisory_only_required")

        failed=sorted(dict.fromkeys(str(x) for x in (event.get("failed_checks") or [])))
        if event["outcome"]=="succeeded" and failed:
            raise ValueError("successful_outcome_cannot_have_failed_checks")

        verification=self._require()
        lines=self._lines()
        previous=GENESIS if not lines else json.loads(lines[-1])["record_hash"]
        record={
            "schema_version":SCHEMA_VERSION,
            "sequence":verification.record_count+1,
            "outcome":event["outcome"],
            "failed_checks":failed,
            "previous_hash":previous,
        }
        record["record_hash"]=_hash(record)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open("a",encoding="utf-8") as handle:
            handle.write(json.dumps(record,sort_keys=True)+"\n")
        return record

    def read(self):
        self._require()
        return [json.loads(x) for x in self._lines() if x.strip()]

    def recurring_blockers(self,min_count=2):
        counts=Counter()
        for record in self.read():
            if record["outcome"]=="failed":
                counts.update(record.get("failed_checks") or [])
        threshold=max(2,int(min_count))
        return [
            {"key":key,"count":count}
            for key,count in sorted(counts.items(),key=lambda x:(-x[1],x[0]))
            if count>=threshold
        ]

    def recommend(self,min_count=2):
        """Return advisory, non-executable hardening proposals only."""
        proposals=[]
        for item in self.recurring_blockers(min_count=min_count):
            key=item["key"];count=item["count"]
            proposals.append({
                "proposal_id":"harden_promotion_"+_safe_id(key),
                "title":f"Harden recurring promotion blocker: {key}",
                "reason":f"{key} blocked {count} verified promotion attempt(s).",
                "risk":"low",
                "success_condition":"A deterministic regression or promoter check prevents or explicitly recovers from the recurring blocker.",
                "score":min(95,85+count),
                "executable":False,
                "source":"verified_promotion_history",
                "advisory_only":True,
            })
        return proposals
