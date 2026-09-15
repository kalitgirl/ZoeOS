from dataclasses import dataclass,asdict,field
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,tempfile

def _now(): return datetime.now(timezone.utc).isoformat()
def _canonical(d): return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

@dataclass
class RuntimeState:
    project_id:str
    active_workflow_id:str|None=None
    installed_skills:list[str]=field(default_factory=list)
    model_health:dict=field(default_factory=dict)
    connectivity_mode:str="offline"
    updated_at:str=field(default_factory=_now)

class RuntimeStateStore:
    def __init__(self,path): self.path=Path(path)
    def save(self,state):
        payload={"schema_version":1,"state":asdict(state)}
        payload["sha256"]=hashlib.sha256(_canonical(payload)).hexdigest()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=self.path.name+".",dir=str(self.path.parent))
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(payload,f,indent=2); f.write("\n"); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    def load(self):
        raw=json.loads(self.path.read_text(encoding="utf-8"))
        expected=raw.pop("sha256")
        if hashlib.sha256(_canonical(raw)).hexdigest()!=expected: raise ValueError("runtime_state_integrity_error")
        if raw.get("schema_version")!=1: raise ValueError("runtime_state_schema_error")
        return RuntimeState(**raw["state"])
