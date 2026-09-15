import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.self_change_preflight import SelfChangePreflight
from zoeos_integration.planner_preflight_bridge import DeclarativeChangeRecipeRegistry,PlannerPreflightBridge,PlannerPreflightBridgeError
class Planner:
    def __init__(self,p): self.p=p
    def propose(self): return {"state":{},"recommended":dict(self.p),"alternatives":[]}
tmp=Path(tempfile.mkdtemp()); (tmp/"zoeos_integration").mkdir(); (tmp/"tests").mkdir()
(tmp/"README.md").write_text("r"); (tmp/"CONTROL.json").write_text("{}"); (tmp/"zoeos_integration"/"target.py").write_text("x"); (tmp/"tests"/"test.py").write_text("pass")
preflight=SelfChangePreflight(tmp,{"inspect_before_change":["README.md","CONTROL.json"]},{"max_files":4,"allowed_prefixes":["zoeos_integration/","tests/"],"required_tests":["compile","smoke"]})
proposal={"proposal_id":"harden_promotion_promotion_release_not_observed","title":"Harden release observation","reason":"recurring blocker","success_condition":"regression passes","executable":False,"source":"verified_promotion_history"}
registry=DeclarativeChangeRecipeRegistry([{"proposal_id":proposal["proposal_id"],"touched_files":["zoeos_integration/target.py","tests/test.py"],"required_tests":["compile","smoke"]}])
result=PlannerPreflightBridge(Planner(proposal),preflight,registry).prepare_next("0.41.0")
assert result["ready_to_stage"] is True and result["execution_authority"] is False
assert len(result["preflight"]["report"]["snapshot_fingerprint"])==64 and len(result["preflight"]["report"]["plan_fingerprint"])==64
unknown=dict(proposal); unknown["proposal_id"]="unknown"
try: PlannerPreflightBridge(Planner(unknown),preflight,registry).prepare_next(); raise AssertionError
except PlannerPreflightBridgeError as e: assert str(e)=="no_declared_recipe:unknown"
exe=dict(proposal); exe["executable"]=True
try: PlannerPreflightBridge(Planner(exe),preflight,registry).prepare_next(); raise AssertionError
except PlannerPreflightBridgeError as e: assert str(e)=="planner_proposal_must_be_advisory"
for recipe,reason in [
 ({"proposal_id":"bad","touched_files":["zoeos_integration/target.py"],"required_tests":["smoke"],"commands":["rm -rf ."]},"recipe_commands_forbidden"),
 ({"proposal_id":"bad","touched_files":["../outside.py"],"required_tests":["smoke"]},"recipe_path_escape"),
 ({"proposal_id":"bad","touched_files":["zoeos_integration/target.py"],"required_tests":[]},"recipe_required_tests_required:bad"),
]:
    try: DeclarativeChangeRecipeRegistry([recipe]); raise AssertionError
    except PlannerPreflightBridgeError as e: assert str(e)==reason
(tmp/"CONTROL.json").unlink()
blocked=PlannerPreflightBridge(Planner(proposal),preflight,registry).prepare_next()
assert blocked["ready_to_stage"] is False and "missing_control_file:CONTROL.json" in blocked["preflight"]["report"]["reasons"]
print(json.dumps({"planner_to_preflight":"pass","fingerprints_created":"pass","unknown_recipe_rejected":"pass","executable_proposal_rejected":"pass","command_recipe_rejected":"pass","path_escape_rejected":"pass","tests_required":"pass","preflight_authority_preserved":"pass","no_execution_authority":"pass"},indent=2))
