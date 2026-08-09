from dataclasses import dataclass, field, asdict
@dataclass(frozen=True)
class SkillSpec:
    skill_id:str; name:str; family:str; description:str; inputs:tuple[str,...]=(); outputs:tuple[str,...]=(); requires_internet:bool=False; enabled:bool=True; metadata:dict=field(default_factory=dict)
class SkillRegistry:
    def __init__(self,skills=None):
        self._skills={}
        for s in skills or []: self.register(s)
    def register(self,s):
        if not s.skill_id: raise ValueError("skill_id_required")
        self._skills[s.skill_id]=s
    def available(self,online=True):
        return sorted([s for s in self._skills.values() if s.enabled and (online or not s.requires_internet)],key=lambda s:s.skill_id)
    def to_manifest(self): return {k:asdict(v) for k,v in sorted(self._skills.items())}
