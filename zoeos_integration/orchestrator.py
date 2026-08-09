from .connectivity import ConnectivityState
from .avatar_activity import AvatarActivityController
class ZoeOrchestrator:
    def __init__(self,registry,connectivity=None,avatar=None): self.registry=registry; self.connectivity=connectivity or ConnectivityState(False); self.avatar=avatar or AvatarActivityController()
    def begin_web_retrieval(self):
        if not self.connectivity.live_web_available: return {"started":False,"reason":"offline","avatar":self.avatar.current.to_dict()}
        return {"started":True,"avatar":self.avatar.on_event("tool_started",source_kind="web",active=True).to_dict()}
    def finish_web_retrieval(self,success=True): return {"finished":True,"success":bool(success),"avatar":self.avatar.on_event("tool_completed" if success else "tool_failed",source_kind="web").to_dict()}

    def preflight_skill(self,skill_id,granted_permissions=(),healthy_skills=None):
        return self.registry.readiness(
            skill_id,
            online=self.connectivity.live_web_available,
            granted_permissions=granted_permissions,
            healthy_skills=healthy_skills,
        ).to_dict()
