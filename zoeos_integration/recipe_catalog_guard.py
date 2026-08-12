from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,re
SCHEMA_VERSION=1
class RecipeCatalogError(ValueError): pass
@dataclass(frozen=True)
class RecipeCatalogVerification:
    ok:bool; fingerprint:str|None; recipe_count:int; reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class RecipeCatalogIntegrityGuard:
    FORBIDDEN_KEYS=frozenset({"command","commands","shell","script","scripts","exec","executable_command","working_directory"})
    def __init__(self,*,allowed_prefixes=(),protected_paths=(),trusted_test_ids=(),max_recipes=64,max_files_per_recipe=12):
        self.allowed_prefixes=tuple(map(str,allowed_prefixes)); self.protected_paths=frozenset(map(str,protected_paths))
        self.trusted_test_ids=frozenset(map(str,trusted_test_ids)); self.max_recipes=max(1,int(max_recipes)); self.max_files=max(1,int(max_files_per_recipe))
    @staticmethod
    def _safe_rel(v):
        p=Path(str(v))
        if p.is_absolute() or ".." in p.parts: raise RecipeCatalogError("recipe_path_escape")
        rel=p.as_posix()
        if not rel or rel==".": raise RecipeCatalogError("recipe_path_invalid")
        return rel
    @staticmethod
    def _safe_id(v):
        s=str(v or "").strip()
        if not s: raise RecipeCatalogError("proposal_id_required")
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,120}",s): raise RecipeCatalogError("proposal_id_invalid:"+s)
        return s
    def validate(self,catalog):
        c=dict(catalog or {}); reasons=[]; recipes=c.get("recipes")
        if c.get("schema_version",1)!=1: reasons.append("schema_version")
        version=str(c.get("component_version") or "").strip()
        if not version: reasons.append("component_version_required")
        if not isinstance(recipes,list): recipes=[]; reasons.append("recipes_must_be_list")
        if len(recipes)>self.max_recipes: reasons.append("too_many_recipes")
        seen=set(); normalized=[]
        for i,raw in enumerate(recipes):
            if not isinstance(raw,dict): reasons.append(f"recipe_not_object:{i}"); continue
            item=dict(raw)
            reasons += [f"forbidden_recipe_key:{i}:{k}" for k in sorted(self.FORBIDDEN_KEYS.intersection(item))]
            try: pid=self._safe_id(item.get("proposal_id"))
            except RecipeCatalogError as e: reasons.append(f"{e}:{i}"); continue
            if pid in seen: reasons.append("duplicate_proposal_id:"+pid)
            seen.add(pid)
            rf=item.get("touched_files")
            if not isinstance(rf,list) or not rf: reasons.append("touched_files_required:"+pid); rf=[]
            if len(rf)>self.max_files: reasons.append("too_many_touched_files:"+pid)
            files=[]
            for rawp in rf:
                try: rel=self._safe_rel(rawp)
                except RecipeCatalogError as e: reasons.append(f"{e}:{pid}"); continue
                if rel in self.protected_paths: reasons.append("protected_path:"+rel)
                if self.allowed_prefixes and not any(rel.startswith(p) for p in self.allowed_prefixes): reasons.append("target_outside_allowed_scope:"+rel)
                files.append(rel)
            if len(files)!=len(set(files)): reasons.append("duplicate_touched_file:"+pid)
            rt=item.get("required_tests")
            if not isinstance(rt,list) or not rt: reasons.append("required_tests_required:"+pid); rt=[]
            tests=[str(x).strip() for x in rt if str(x).strip()]
            if len(tests)!=len(set(tests)): reasons.append("duplicate_test_id:"+pid)
            if self.trusted_test_ids:
                reasons += ["untrusted_test_id:"+x for x in tests if x not in self.trusted_test_ids]
            normalized.append({"proposal_id":pid,"touched_files":sorted(dict.fromkeys(files)),"required_tests":sorted(dict.fromkeys(tests))})
        normalized.sort(key=lambda x:x["proposal_id"])
        fp=_sha(_canonical({"schema_version":1,"component_version":version,"recipes":normalized}))
        reasons=tuple(dict.fromkeys(reasons))
        return RecipeCatalogVerification(not reasons,fp if not reasons else None,len(normalized),reasons)
    def seal(self,catalog):
        v=self.validate(catalog)
        if not v.ok: raise RecipeCatalogError("|".join(v.reasons))
        out=dict(catalog); out["schema_version"]=1; out["catalog_fingerprint"]=v.fingerprint; return out
    def verify_sealed(self,catalog):
        c=dict(catalog or {}); expected=str(c.pop("catalog_fingerprint",""))
        v=self.validate(c); reasons=list(v.reasons)
        if len(expected)!=64: reasons.append("catalog_fingerprint_missing")
        elif v.fingerprint!=expected: reasons.append("catalog_fingerprint_mismatch")
        reasons=tuple(dict.fromkeys(reasons))
        return RecipeCatalogVerification(not reasons,expected if not reasons else None,v.recipe_count,reasons)
