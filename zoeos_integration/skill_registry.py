from dataclasses import dataclass,field,asdict
from pathlib import Path
from .skill_manifest import load_manifest,SkillManifestError
@dataclass(frozen=True)
class SkillSpec:
    skill_id:str; name:str; family:str; description:str; inputs:tuple[str,...]=(); outputs:tuple[str,...]=()
    requires_internet:bool=False; enabled:bool=True; metadata:dict=field(default_factory=dict)
class SkillRegistry:
    def __init__(self,skills=None):
        self._skills={}
        for s in skills or []:self.register(s)
    def register(self,s):
        if not s.skill_id:raise ValueError("skill_id_required")
        if s.skill_id in self._skills:raise ValueError("duplicate_skill_id:"+s.skill_id)
        self._skills[s.skill_id]=s
    @classmethod
    def discover(cls,skills_root):
        root=Path(skills_root); r=cls(); ids=[]
        for p in sorted(root.glob("*/manifest.json")):
            instructions=p.with_name("SKILL.md")
            if not instructions.is_file() or not instructions.read_text(encoding="utf-8").strip():
                raise SkillManifestError(str(p.parent)+":missing_or_empty_SKILL.md")
            m=load_manifest(p)
            if m.status=="disabled":continue
            r.register(SkillSpec(m.skill_id,m.name,m.family,m.description,m.inputs,m.outputs,m.requires_internet,True,
              {"manifest_path":str(p.relative_to(root.parent)),"permissions":list(m.permissions),"tests":list(m.tests),"status":m.status,"entrypoint":m.entrypoint,"dependencies":list(m.dependencies)}))
            ids.append(m.skill_id)
        return r,ids
    def get(self,x):return self._skills.get(x)
    def available(self,online=True):
        return sorted([s for s in self._skills.values() if s.enabled and (online or not s.requires_internet)],key=lambda s:s.skill_id)
    def to_manifest(self):return {k:asdict(v) for k,v in sorted(self._skills.items())}

    def readiness(self,skill_id,**runtime):
        from .skill_readiness import SkillReadinessResolver
        return SkillReadinessResolver(self,**runtime).check(skill_id)

    def ready(self,**runtime):
        from .skill_readiness import SkillReadinessResolver
        return SkillReadinessResolver(self,**runtime).ready_skills()
