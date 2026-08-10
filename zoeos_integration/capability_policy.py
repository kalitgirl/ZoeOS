from dataclasses import dataclass
SENSITIVE=("token","secret","password","api_key","apikey","private_key")
@dataclass(frozen=True)
class CapabilityDecision:
    allowed:bool; reasons:tuple[str,...]
class CapabilityPolicy:
    def __init__(self,granted_permissions=()): self.granted_permissions=set(granted_permissions)
    def validate_request(self,required_permissions=(),metadata=None):
        reasons=["permission_missing:"+x for x in sorted(set(required_permissions)-self.granted_permissions)]
        for k in (metadata or {}):
            if any(t in k.lower() for t in SENSITIVE): reasons.append("secret_material_forbidden_in_skill_metadata:"+k)
        return CapabilityDecision(not reasons,tuple(reasons))
