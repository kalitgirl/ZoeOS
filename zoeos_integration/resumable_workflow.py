from dataclasses import dataclass,asdict
from pathlib import Path
from datetime import datetime,timezone
import json,os,tempfile

def _now(): return datetime.now(timezone.utc).isoformat()
@dataclass
class WorkflowCheckpoint:
    workflow_id:str; graph_order:list[str]; completed:list[str]; failed_task:str|None=None; status:str="running"; updated_at:str=""
    def to_dict(self):
        d=asdict(self); d["updated_at"]=self.updated_at or _now(); return d
class ResumableWorkflowRunner:
    def __init__(self,graph,checkpoint_path): self.graph=graph; self.checkpoint_path=Path(checkpoint_path)
    def _save(self,cp):
        self.checkpoint_path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix="checkpoint.",dir=str(self.checkpoint_path.parent))
        try:
            with os.fdopen(fd,"w") as f:
                json.dump(cp.to_dict(),f,indent=2); f.write("\n"); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,self.checkpoint_path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    def load_checkpoint(self,wid):
        if not self.checkpoint_path.exists(): return WorkflowCheckpoint(wid,self.graph.topological_order(),[])
        d=json.loads(self.checkpoint_path.read_text())
        if d["workflow_id"]!=wid: raise ValueError("workflow_id_mismatch")
        if d["graph_order"]!=self.graph.topological_order(): raise ValueError("workflow_graph_changed")
        return WorkflowCheckpoint(**d)
    def run(self,wid,executors):
        cp=self.load_checkpoint(wid); completed=set(cp.completed); cp.failed_task=None; cp.status="running"; self._save(cp)
        for tid in cp.graph_order:
            if tid in completed: continue
            node=self.graph.nodes[tid]; ex=executors.get(node.skill_id)
            if ex is None: cp.failed_task=tid; cp.status="blocked"; self._save(cp); return cp
            try: ex(node)
            except Exception: cp.failed_task=tid; cp.status="failed"; self._save(cp); return cp
            cp.completed.append(tid); completed.add(tid); self._save(cp)
        cp.status="succeeded"; self._save(cp); return cp
    def rollback_to(self,wid,keep_completed):
        cp=self.load_checkpoint(wid); allowed=set(cp.graph_order[:int(keep_completed)])
        cp.completed=[x for x in cp.completed if x in allowed]; cp.failed_task=None; cp.status="rolled_back"; self._save(cp); return cp
