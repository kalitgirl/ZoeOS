from dataclasses import dataclass,asdict
from datetime import datetime,timezone
import hashlib
def _clamp(v,d=.5):
    try:return max(0,min(1,float(v)))
    except:return d
@dataclass
class EvidenceItem:
    title:str; content:str; source_kind:str; source_name:str
    source_ref:str|None=None; authority:float=.5; confidence:float=.5; freshness:float=.5
    retrieved_at:str|None=None; evidence_id:str|None=None
    def __post_init__(self):
        self.authority=_clamp(self.authority); self.confidence=_clamp(self.confidence); self.freshness=_clamp(self.freshness)
        if not self.retrieved_at:self.retrieved_at=datetime.now(timezone.utc).isoformat()
        if not self.evidence_id:
            raw="|".join([self.source_kind or "",self.source_name or "",self.source_ref or "",self.title or "",self.content or ""])
            self.evidence_id="ev_"+hashlib.sha256(raw.encode()).hexdigest()[:20]
    def to_dict(self):return asdict(self)
def normalize_evidence(item,source_kind,source_name):
    if isinstance(item,EvidenceItem):return item.to_dict()
    if isinstance(item,str):item={"title":"Retrieved evidence","content":item}
    if not isinstance(item,dict):item={"title":"Retrieved evidence","content":repr(item)}
    return EvidenceItem(str(item.get("title") or "Retrieved evidence"),str(item.get("content") or ""),str(item.get("source_kind") or source_kind),str(item.get("source_name") or source_name),item.get("source_ref"),item.get("authority",.5),item.get("confidence",.5),item.get("freshness",.5)).to_dict()
