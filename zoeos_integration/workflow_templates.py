from dataclasses import dataclass,asdict
from pathlib import Path
import json
@dataclass(frozen=True)
class WorkflowTemplate:
    template_id:str; description:str; task_graph:dict; success_count:int=0; failure_count:int=0; enabled:bool=True
    @property
    def confidence(self):
        n=self.success_count+self.failure_count
        return 0.0 if n==0 else self.success_count/n
class WorkflowTemplateStore:
    def __init__(self,path): self.path=Path(path)
    def _read(self): return {} if not self.path.exists() else json.loads(self.path.read_text())
    def save(self,t):
        d=self._read(); d[t.template_id]=asdict(t); self.path.parent.mkdir(parents=True,exist_ok=True); self.path.write_text(json.dumps(d,indent=2)+"\n")
    def record_outcome(self,tid,succeeded):
        d=self._read(); key="success_count" if succeeded else "failure_count"; d[tid][key]=int(d[tid].get(key,0))+1; self.path.write_text(json.dumps(d,indent=2)+"\n")
    def recommend(self,min_successes=2,min_confidence=.75):
        out=[]
        for x in self._read().values():
            t=WorkflowTemplate(**x)
            if t.enabled and t.success_count>=min_successes and t.confidence>=min_confidence: out.append(t)
        return sorted(out,key=lambda x:(-x.confidence,-x.success_count,x.template_id))
