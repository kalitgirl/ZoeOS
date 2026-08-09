from dataclasses import dataclass,asdict
from datetime import datetime,timezone
from pathlib import Path
import json
@dataclass
class ToolAuditEvent:
    request_id:str; source_kind:str; tool_name:str; status:str; evidence_count:int=0; error:str|None=None; created_at:str|None=None
    def __post_init__(self):
        if not self.created_at:self.created_at=datetime.now(timezone.utc).isoformat()
    def to_dict(self):return asdict(self)
class JsonlAuditLog:
    def __init__(self,path):self.path=Path(path)
    def append(self,event):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open("a",encoding="utf-8") as f:f.write(json.dumps(event.to_dict())+"\n")
