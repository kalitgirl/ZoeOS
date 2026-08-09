import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.skill_registry import SkillRegistry,SkillSpec
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.orchestrator import ZoeOrchestrator

web=SkillSpec("web_research","Web","Research","Fresh research",requires_internet=True,metadata={"permissions":["network.read"],"status":"registered"})
local=SkillSpec("local_tool","Local","Utility","Local utility",metadata={"permissions":[],"status":"registered"})
registry=SkillRegistry([web,local])

o=ZoeOrchestrator(registry,ConnectivityState(False))
assert o.preflight_skill("web_research",{"network.read"},{"web_research","local_tool"})["ready"] is False

calls=[]; events=[]; avatar=AvatarActivityController()
blocked=ZoeOrchestrator(registry,ConnectivityState(False),avatar).execute_skill(
    "web_research",lambda p:calls.append(p),
    granted_permissions={"network.read"},healthy_skills={"web_research","local_tool"},event_hook=events.append)
assert blocked["status"]=="blocked" and blocked["started"] is False
assert calls==[] and avatar.current.prop is None and events[-1]["status"]=="blocked"

perm=ZoeOrchestrator(registry,ConnectivityState(True)).execute_skill(
    "web_research",lambda p:{"bad":True},granted_permissions=set(),healthy_skills={"web_research","local_tool"})
assert perm["status"]=="blocked" and "permission_missing:network.read" in perm["blockers"]

avatar=AvatarActivityController(); observed={}
def ok(payload):
    observed["prop"]=avatar.current.prop
    return {"evidence_count":3}
success=ZoeOrchestrator(registry,ConnectivityState(True),avatar).execute_skill(
    "web_research",ok,payload={"q":"zoe"},
    granted_permissions={"network.read"},healthy_skills={"web_research","local_tool"})
assert success["status"]=="succeeded" and success["result_summary"]=={"evidence_count":3}
assert observed["prop"]=="smartphone" and avatar.current.prop is None

avatar=AvatarActivityController()
def boom(_):
    assert avatar.current.prop=="smartphone"
    raise RuntimeError("provider unavailable")
failed=ZoeOrchestrator(registry,ConnectivityState(True),avatar).execute_skill(
    "web_research",boom,granted_permissions={"network.read"},healthy_skills={"web_research","local_tool"})
assert failed["status"]=="failed" and failed["preflight_ready"] is True and failed["started"] is True
assert "provider unavailable" in failed["error"] and avatar.current.prop is None

def broken(_): raise RuntimeError("ledger down")
safe=ZoeOrchestrator(registry,ConnectivityState(True)).execute_skill(
    "local_tool",lambda p:{"ok":True},healthy_skills={"web_research","local_tool"},event_hook=broken)
assert safe["status"]=="succeeded"

print(json.dumps({
 "v09_live_preflight_api_preserved":"pass",
 "blocked_executor_not_called":"pass",
 "blocked_web_no_fake_phone":"pass",
 "permission_block_distinct":"pass",
 "successful_execution_receipt":"pass",
 "failed_execution_receipt":"pass",
 "web_phone_only_during_real_execution":"pass",
 "event_hook_failure_isolated":"pass"
},indent=2))
