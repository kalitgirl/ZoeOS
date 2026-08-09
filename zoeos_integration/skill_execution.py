from __future__ import annotations
from dataclasses import dataclass,asdict
from datetime import datetime,timezone
import uuid

def _now(): return datetime.now(timezone.utc).isoformat()

@dataclass(frozen=True)
class SkillExecutionReceipt:
    execution_id:str
    skill_id:str
    status:str
    preflight_ready:bool
    blockers:tuple[str,...]
    warnings:tuple[str,...]
    started:bool
    succeeded:bool
    error:str|None
    result_summary:dict
    created_at:str
    completed_at:str
    def to_dict(self): return asdict(self)

class SkillExecutionController:
    """Execute only host-supplied callbacks after a deterministic readiness check."""
    def __init__(self,registry,*,online=False,granted_permissions=(),healthy_skills=None,event_hook=None):
        self.registry=registry
        self.online=bool(online)
        self.granted_permissions=set(granted_permissions or ())
        self.healthy_skills=healthy_skills
        self.event_hook=event_hook

    def _readiness(self,skill_id):
        return self.registry.readiness(
            skill_id,
            online=self.online,
            granted_permissions=self.granted_permissions,
            healthy_skills=self.healthy_skills,
        )

    def _emit(self,receipt):
        if self.event_hook is None:return
        try:self.event_hook(receipt.to_dict())
        except Exception:pass

    def execute(self,skill_id,executor,*,payload=None):
        created=_now()
        execution_id="exec_"+uuid.uuid4().hex
        readiness=self._readiness(skill_id)
        if not readiness.ready:
            receipt=SkillExecutionReceipt(execution_id,skill_id,"blocked",False,tuple(readiness.blockers),tuple(readiness.warnings),False,False,None,{},created,_now())
            self._emit(receipt); return receipt
        try:
            result=executor(payload)
            summary=result if isinstance(result,dict) else {"type":type(result).__name__}
            receipt=SkillExecutionReceipt(execution_id,skill_id,"succeeded",True,(),tuple(readiness.warnings),True,True,None,summary,created,_now())
        except Exception as exc:
            receipt=SkillExecutionReceipt(execution_id,skill_id,"failed",True,(),tuple(readiness.warnings),True,False,f"{exc.__class__.__name__}: {exc}",{},created,_now())
        self._emit(receipt)
        return receipt
