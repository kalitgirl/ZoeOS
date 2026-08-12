from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
SCHEMA_VERSION=1
class RecipeProvenanceError(ValueError): pass
@dataclass(frozen=True)
class RecipeProvenanceVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _sha(v): return hashlib.sha256(v).hexdigest()
class SealedRecipePreflightProvenance:
    @staticmethod
    def _safe_rel(v):
        p=Path(str(v))
        if p.is_absolute() or ".." in p.parts: raise RecipeProvenanceError("recipe_path_escape")
        return p.as_posix()
    @staticmethod
    def recipe_fingerprint(recipe):
        recipe=dict(recipe or {})
        material={"proposal_id":str(recipe.get("proposal_id") or ""),"touched_files":sorted(dict.fromkeys(SealedRecipePreflightProvenance._safe_rel(x) for x in (recipe.get("touched_files") or []))),"required_tests":sorted(dict.fromkeys(str(x).strip() for x in (recipe.get("required_tests") or []) if str(x).strip()))}
        return _sha(_canonical(material))
    def build(self,bridge_result,*,baseline_commit,component_version):
        result=dict(bridge_result or {}); reasons=[]
        if result.get("execution_authority") is not False: reasons.append("bridge_execution_authority_forbidden")
        if result.get("ready_to_stage") is not True: reasons.append("preflight_not_ready")
        catalog_fp=str(result.get("catalog_fingerprint") or "")
        if len(catalog_fp)!=64: reasons.append("catalog_fingerprint_required")
        recipe=dict(result.get("recipe") or {}); preflight=dict(result.get("preflight") or {}); report=dict(preflight.get("report") or {}); plan=dict(preflight.get("plan") or {})
        if report.get("ready_to_stage") is not True: reasons.append("preflight_report_not_ready")
        snapshot_fp=str(report.get("snapshot_fingerprint") or ""); plan_fp=str(report.get("plan_fingerprint") or "")
        if len(snapshot_fp)!=64: reasons.append("snapshot_fingerprint_required")
        if len(plan_fp)!=64: reasons.append("plan_fingerprint_required")
        proposal_id=str(recipe.get("proposal_id") or "")
        if not proposal_id: reasons.append("recipe_proposal_id_required")
        if str(plan.get("proposal_id") or "")!=proposal_id: reasons.append("recipe_plan_proposal_mismatch")
        recipe_files=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (recipe.get("touched_files") or []))))
        plan_files=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (plan.get("touched_files") or []))))
        if recipe_files!=plan_files: reasons.append("recipe_plan_files_mismatch")
        recipe_tests=tuple(sorted(dict.fromkeys(str(x) for x in (recipe.get("required_tests") or []))))
        plan_tests=tuple(sorted(dict.fromkeys(str(x) for x in (plan.get("required_tests") or []))))
        if recipe_tests!=plan_tests: reasons.append("recipe_plan_tests_mismatch")
        if not str(baseline_commit or ""): reasons.append("baseline_commit_required")
        if not str(component_version or ""): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise RecipeProvenanceError("|".join(reasons))
        record={"schema_version":1,"component_version":str(component_version),"baseline_commit":str(baseline_commit),"proposal_id":proposal_id,"catalog_fingerprint":catalog_fp,"recipe_fingerprint":self.recipe_fingerprint(recipe),"snapshot_fingerprint":snapshot_fp,"plan_fingerprint":plan_fp,"touched_files":list(recipe_files),"required_tests":list(recipe_tests),"preflight_ready_to_stage":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        record["provenance_fingerprint"]=_sha(_canonical(record)); return record
    @staticmethod
    def verify(record):
        r=dict(record or {}); reasons=[]; expected=str(r.get("provenance_fingerprint") or ""); material=dict(r); material.pop("provenance_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(expected)!=64: reasons.append("provenance_fingerprint_missing")
        elif _sha(_canonical(material))!=expected: reasons.append("provenance_fingerprint_mismatch")
        for key in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        if r.get("preflight_ready_to_stage") is not True: reasons.append("preflight_ready_required")
        return RecipeProvenanceVerification(not reasons,tuple(reasons))
    @staticmethod
    def write(record,path):
        v=SealedRecipePreflightProvenance.verify(record)
        if not v.ok: raise RecipeProvenanceError("invalid_recipe_provenance:"+",".join(v.reasons))
        path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix(path.suffix+".tmp"); tmp.write_text(json.dumps(record,sort_keys=True,indent=2)+"\n"); tmp.replace(path); return path
