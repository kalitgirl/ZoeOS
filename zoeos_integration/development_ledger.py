from pathlib import Path
from datetime import datetime,timezone
import json
class DevelopmentLedger:
    def __init__(self,path):self.path=Path(path)
    def append(self,event_type,version,outcome,detail=None,metadata=None):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        e={"event_type":event_type,"version":version,"outcome":outcome,"detail":detail,"metadata":metadata or {},"created_at":datetime.now(timezone.utc).isoformat()}
        with self.path.open("a") as f:f.write(json.dumps(e)+"\n")
        return e
    def read(self):
        if not self.path.exists():return []
        return [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]
