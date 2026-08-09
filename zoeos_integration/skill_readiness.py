from __future__ import annotations
from dataclasses import dataclass,asdict

@dataclass(frozen=True)
class SkillReadiness:
    skill_id:str
    ready:bool
    blockers:tuple[str,...]
    warnings:tuple[str,...]=()
    def to_dict(self): return asdict(self)

class SkillReadinessResolver:
    """Deterministic gate between skill discovery and Cognitive Core invocation."""
    def __init__(self,registry,*,online=False,granted_permissions=(),healthy_skills=None):
        self.registry=registry
        self.online=bool(online)
        self.granted_permissions=set(granted_permissions or ())
        self.healthy_skills=None if healthy_skills is None else set(healthy_skills)

    def check(self,skill_id,_stack=()):
        skill=self.registry.get(skill_id)
        if skill is None:
            return SkillReadiness(skill_id,False,("skill_not_registered",))
        if skill_id in _stack:
            return SkillReadiness(skill_id,False,("dependency_cycle",))
        blockers=[]; warnings=[]
        if not skill.enabled: blockers.append("skill_disabled")
        if skill.requires_internet and not self.online: blockers.append("internet_unavailable")
        required=set(skill.metadata.get("permissions") or ())
        missing=sorted(required-self.granted_permissions)
        blockers.extend("permission_missing:"+x for x in missing)
        if self.healthy_skills is not None and skill_id not in self.healthy_skills:
            blockers.append("health_check_not_passing")
        deps=tuple(skill.metadata.get("dependencies") or ())
        for dep in deps:
            d=self.check(dep,_stack+(skill_id,))
            if not d.ready:
                blockers.append("dependency_not_ready:"+dep)
        if skill.metadata.get("status")=="experimental":
            warnings.append("experimental_skill")
        return SkillReadiness(skill_id,not blockers,tuple(blockers),tuple(warnings))

    def ready_skills(self):
        out=[]
        for skill_id in sorted(self.registry.to_manifest()):
            report=self.check(skill_id)
            if report.ready: out.append(self.registry.get(skill_id))
        return out
