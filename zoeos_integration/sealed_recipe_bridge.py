from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from pathlib import Path

class SealedRecipeBridgeError(ValueError): pass

@dataclass(frozen=True)
class Recipe:
    proposal_id:str
    touched_files:tuple[str,...]
    required_tests:tuple[str,...]
    def to_dict(self): return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

def _fingerprint(catalog):
    recipes=[]
    for raw in catalog.get("recipes") or []:
        item=dict(raw)
        recipes.append({
            "proposal_id":str(item.get("proposal_id") or ""),
            "touched_files":sorted(dict.fromkeys(str(x) for x in (item.get("touched_files") or []))),
            "required_tests":sorted(dict.fromkeys(str(x) for x in (item.get("required_tests") or []))),
        })
    recipes.sort(key=lambda x:x["proposal_id"])
    material={
        "schema_version":int(catalog.get("schema_version",1)),
        "component_version":str(catalog.get("component_version") or ""),
        "recipes":recipes,
    }
    return hashlib.sha256(_canonical(material)).hexdigest()

class VerifiedSealedRecipeRegistry:
    def __init__(self,sealed_catalog):
        catalog=dict(sealed_catalog or {})
        expected=str(catalog.get("catalog_fingerprint") or "")
        if len(expected)!=64:
            raise SealedRecipeBridgeError("catalog_fingerprint_missing")
        actual=_fingerprint(catalog)
        if actual!=expected:
            raise SealedRecipeBridgeError("catalog_fingerprint_mismatch")
        if int(catalog.get("schema_version",1))!=1:
            raise SealedRecipeBridgeError("catalog_schema_version")
        self.catalog_fingerprint=expected
        self._recipes={}
        for raw in catalog.get("recipes") or []:
            item=dict(raw)
            pid=str(item.get("proposal_id") or "").strip()
            if not pid: raise SealedRecipeBridgeError("proposal_id_required")
            if pid in self._recipes: raise SealedRecipeBridgeError("duplicate_proposal_id:"+pid)
            files=[]
            for x in item.get("touched_files") or []:
                p=Path(str(x))
                if p.is_absolute() or ".." in p.parts: raise SealedRecipeBridgeError("recipe_path_escape")
                files.append(p.as_posix())
            tests=[str(x).strip() for x in item.get("required_tests") or [] if str(x).strip()]
            if not files: raise SealedRecipeBridgeError("touched_files_required:"+pid)
            if not tests: raise SealedRecipeBridgeError("required_tests_required:"+pid)
            self._recipes[pid]=Recipe(pid,tuple(sorted(dict.fromkeys(files))),tuple(sorted(dict.fromkeys(tests))))
    def get(self,pid): return self._recipes.get(str(pid or ""))

class SealedCatalogPlannerPreflightBridge:
    def __init__(self,planner,preflight,registry):
        if not isinstance(registry,VerifiedSealedRecipeRegistry):
            raise SealedRecipeBridgeError("verified_sealed_registry_required")
        self.planner=planner; self.preflight=preflight; self.registry=registry
    def prepare_next(self,system_version=None):
        result=dict(self.planner.propose() or {})
        proposal=dict(result.get("recommended") or {})
        if proposal.get("executable") is True:
            raise SealedRecipeBridgeError("planner_proposal_must_be_advisory")
        pid=str(proposal.get("proposal_id") or "")
        if not pid: raise SealedRecipeBridgeError("planner_proposal_id_required")
        recipe=self.registry.get(pid)
        if recipe is None: raise SealedRecipeBridgeError("no_sealed_recipe:"+pid)
        bundle=self.preflight.prepare(
            proposal,
            touched_files=list(recipe.touched_files),
            required_tests=list(recipe.required_tests),
            system_version=system_version,
        )
        return {
            "planner":result,
            "catalog_fingerprint":self.registry.catalog_fingerprint,
            "recipe":recipe.to_dict(),
            "preflight":bundle,
            "ready_to_stage":bool(bundle["report"]["ready_to_stage"]),
            "execution_authority":False,
        }
