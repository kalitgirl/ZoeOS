from dataclasses import dataclass,asdict,field
from collections import defaultdict,deque

@dataclass(frozen=True)
class TaskNode:
    task_id:str
    skill_id:str
    depends_on:tuple[str,...]=()
    inputs:dict=field(default_factory=dict)
    def to_dict(self): return asdict(self)

class TaskGraph:
    def __init__(self,nodes):
        nodes=list(nodes); self.nodes={n.task_id:n for n in nodes}
        if len(self.nodes)!=len(nodes): raise ValueError("duplicate_task_id")
        self._validate()
    def _validate(self):
        for n in self.nodes.values():
            for d in n.depends_on:
                if d not in self.nodes: raise ValueError(f"missing_dependency:{n.task_id}:{d}")
                if d==n.task_id: raise ValueError(f"self_dependency:{n.task_id}")
        self.topological_order()
    def topological_order(self):
        indeg={k:0 for k in self.nodes}; children=defaultdict(list)
        for n in self.nodes.values():
            for d in n.depends_on:
                indeg[n.task_id]+=1; children[d].append(n.task_id)
        q=deque(sorted(k for k,v in indeg.items() if v==0)); out=[]
        while q:
            x=q.popleft(); out.append(x)
            for c in sorted(children[x]):
                indeg[c]-=1
                if indeg[c]==0: q.append(c)
        if len(out)!=len(self.nodes): raise ValueError("dependency_cycle")
        return out
    def to_manifest(self):
        order=self.topological_order(); return {"order":order,"tasks":[self.nodes[k].to_dict() for k in order]}
