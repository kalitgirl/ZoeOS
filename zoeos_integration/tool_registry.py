from dataclasses import dataclass,field
from .capabilities import canonical_source
from .evidence import normalize_evidence
from .audit import ToolAuditEvent
@dataclass
class ToolRecord:
    name:str;source_kind:str;tool:object;priority:int=100;enabled:bool=True;metadata:dict=field(default_factory=dict)
class ToolRegistry:
    def __init__(self,audit_log=None):self._tools={};self.audit_log=audit_log
    def register(self,tool,priority=None,enabled=True,metadata=None):
        n=getattr(tool,"name",tool.__class__.__name__);s=canonical_source(getattr(tool,"source_kind",None))
        if not s:raise ValueError("Tool must define source_kind")
        self._tools[n]=ToolRecord(n,s,tool,priority if priority is not None else int(getattr(tool,"priority",100)),enabled,metadata or {});return n
    def for_source(self,s):
        s=canonical_source(s);out=[]
        for r in self._tools.values():
            if not r.enabled or r.source_kind!=s:continue
            try:
                if not r.tool.available():continue
            except:continue
            out.append(r)
        return sorted(out,key=lambda x:(x.priority,x.name))
    def retrieve(self,s,q,p,c,max_tools=2):
        s=canonical_source(s);ev=[];used=[];errors=[];rid=c.get("request_id","unknown")
        for r in self.for_source(s)[:max_tools]:
            try:
                items=[normalize_evidence(x,s,r.name) for x in (r.tool.retrieve(q,p,c) or [])];ev+=items;used.append(r.name)
                if self.audit_log:self.audit_log.append(ToolAuditEvent(rid,s,r.name,"ok",len(items)))
            except Exception as e:
                errors.append({"tool":r.name,"error":str(e)})
                if self.audit_log:self.audit_log.append(ToolAuditEvent(rid,s,r.name,"error",0,str(e)))
        return {"evidence":ev,"used_tools":used,"errors":errors}
