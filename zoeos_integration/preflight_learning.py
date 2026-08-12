from __future__ import annotations
from collections import Counter
from dataclasses import dataclass,asdict
from pathlib import Path
from threading import RLock
import hashlib,json

SCHEMA_VERSION=1
GENESIS_HASH="GENESIS"

class PreflightLedgerIntegrityError(RuntimeError):
    pass

@dataclass(frozen=True)
class PreflightLedgerVerification:
    ok:bool
    record_count:int
    bad_line:int|None=None
    reason:str|None=None
    def to_dict(self): return asdict(self)

def _canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _hash(material):
    return hashlib.sha256(_canonical(material)).hexdigest()

def _reason_class(reason):
    text=str(reason or "")
    return text.split(":",1)[0] or "unknown"

class PreflightLearningLedger:
    """Privacy-minimised, append-only hash chain for self-change preflight outcomes."""
    def __init__(self,path):
        self.path=Path(path)
        self._lock=RLock()

    def _lines(self):
        if not self.path.exists(): return []
        return self.path.read_text(encoding="utf-8").splitlines()

    def verify_integrity(self):
        with self._lock:
            previous=GENESIS_HASH
            count=0
            for line_no,line in enumerate(self._lines(),start=1):
                if not line.strip():
                    return PreflightLedgerVerification(False,count,line_no,"blank_line")
                try: record=json.loads(line)
                except Exception:
                    return PreflightLedgerVerification(False,count,line_no,"invalid_json")
                if record.get("schema_version")!=SCHEMA_VERSION:
                    return PreflightLedgerVerification(False,count,line_no,"schema_version")
                if record.get("sequence")!=count+1:
                    return PreflightLedgerVerification(False,count,line_no,"sequence")
                if record.get("previous_hash")!=previous:
                    return PreflightLedgerVerification(False,count,line_no,"previous_hash")
                expected=record.get("record_hash")
                if not isinstance(expected,str):
                    return PreflightLedgerVerification(False,count,line_no,"record_hash_missing")
                material=dict(record); material.pop("record_hash",None)
                if _hash(material)!=expected:
                    return PreflightLedgerVerification(False,count,line_no,"record_hash_mismatch")
                previous=expected
                count+=1
            return PreflightLedgerVerification(True,count)

    def _require_integrity(self):
        verification=self.verify_integrity()
        if not verification.ok:
            raise PreflightLedgerIntegrityError(
                f"preflight_ledger_corrupt:line={verification.bad_line}:reason={verification.reason}"
            )
        return verification

    def append(self,event):
        with self._lock:
            event=dict(event or {})
            verification=self._require_integrity()
            lines=self._lines()
            previous=GENESIS_HASH if not lines else json.loads(lines[-1])["record_hash"]
            reasons=[_reason_class(x) for x in (event.get("reasons") or [])]
            record={
                "schema_version":SCHEMA_VERSION,
                "sequence":verification.record_count+1,
                "phase":str(event.get("phase") or "unknown"),
                "proposal_id":str(event.get("proposal_id") or ""),
                "ready_to_stage":bool(event.get("ready_to_stage")),
                "reason_classes":sorted(dict.fromkeys(reasons)),
                "snapshot_fingerprint":event.get("snapshot_fingerprint"),
                "plan_fingerprint":event.get("plan_fingerprint"),
                "previous_hash":previous,
            }
            record["record_hash"]=_hash(record)
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with self.path.open("a",encoding="utf-8") as handle:
                handle.write(json.dumps(record,sort_keys=True,ensure_ascii=False)+"\n")
            return record

    def __call__(self,event):
        return self.append(event)

    def read(self):
        with self._lock:
            self._require_integrity()
            return [json.loads(x) for x in self._lines() if x.strip()]

    def learning_signals(self,min_count=2):
        counts=Counter()
        for record in self.read():
            if record.get("ready_to_stage"): continue
            counts.update(record.get("reason_classes") or [])
        return [
            {
                "kind":"recurring_preflight_failure",
                "key":reason,
                "count":count,
                "advisory_only":True,
            }
            for reason,count in sorted(counts.items(),key=lambda item:(-item[1],item[0]))
            if count>=max(2,int(min_count))
        ]
