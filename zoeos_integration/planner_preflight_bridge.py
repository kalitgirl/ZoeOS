from dataclasses import dataclass,asdict
from pathlib import Path
class PlannerPreflightBridgeError(ValueError): pass
@dataclass(frozen=True)
class ChangeRecipe:
    proposal_id:str; touched_files:tuple[str,...]; required_tests:tuple[str,...]
    def to_dict(self): return asdict(self)
class DeclarativeChangeRecipeRegistry:
    def __init__(self,recipes):
        self._recipes={}
        for raw in recipes or []:
            item=dict(raw or {})
            if item.get("commands") or item.get("shell") or item.get("script"): raise PlannerPreflightBridgeError("recipe_commands_forbidden")
            pid=str(item.get("proposal_id") or "").strip()
            if not pid: raise PlannerPreflightBridgeError("recipe_proposal_id_required")
            if pid in self._recipes: raise PlannerPreflightBridgeError("duplicate_recipe:"+pid)
            touched=tuple(self._safe(x) for x in item.get("touched_files") or [])
            tests=tuple(str(x).strip() for x in item.get("required_tests") or [] if str(x).strip())
            if not touched: raise PlannerPreflightBridgeError("recipe_touched_files_required:"+pid)
            if not tests: raise PlannerPreflightBridgeError("recipe_required_tests_required:"+pid)
            self._recipes[pid]=ChangeRecipe(pid,touched,tests)
    def _safe(self,value):
        p=Path(str(value))
        if p.is_absolute() or ".." in p.parts: raise PlannerPreflightBridgeError("recipe_path_escape")
        return p.as_posix()
    def get(self,pid): return self._recipes.get(str(pid or ""))
class PlannerPreflightBridge:
    def __init__(self,planner,preflight,recipe_registry): self.planner=planner; self.preflight=preflight; self.recipe_registry=recipe_registry
    def prepare_next(self,system_version=None):
        planner_result=dict(self.planner.propose() or {}); proposal=dict(planner_result.get("recommended") or {})
        if proposal.get("executable") is True: raise PlannerPreflightBridgeError("planner_proposal_must_be_advisory")
        pid=str(proposal.get("proposal_id") or "")
        if not pid: raise PlannerPreflightBridgeError("planner_proposal_id_required")
        recipe=self.recipe_registry.get(pid)
        if recipe is None: raise PlannerPreflightBridgeError("no_declared_recipe:"+pid)
        bundle=self.preflight.prepare(proposal,touched_files=list(recipe.touched_files),required_tests=list(recipe.required_tests),system_version=system_version)
        return {"planner":planner_result,"recipe":recipe.to_dict(),"preflight":bundle,"ready_to_stage":bundle["report"]["ready_to_stage"],"execution_authority":False}
