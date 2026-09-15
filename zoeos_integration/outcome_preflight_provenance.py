from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
class OutcomePreflightProvenanceError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool; reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class OutcomePreflightProvenance:
    @staticmethod
    def _safe(v):
        p=Path(str(v))
        if p.is_absolute() or ".." in p.parts: raise OutcomePreflightProvenanceError("provenance_path_escape")
        return p.as_posix()
    @classmethod
    def build(cls,data,*,component_version):
        d=dict(data or {}); reasons=[]
        if d.get("outcome_recipe_preflight") is not True: reasons.append("outcome_recipe_preflight_required")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if d.get(k) is not False: reasons.append(k+"_must_be_false")
        prop=dict((d.get("planner") or {}).get("recommended") or {})
        recipe=dict(d.get("recipe") or {}); pre=dict(d.get("preflight") or {})
        plan=dict(pre.get("plan") or {}); report=dict(pre.get("report") or {})
        original=str(d.get("original_learned_proposal_id") or "")
        recipe_fp=str(d.get("learned_recipe_fingerprint") or "")
        failure=str(d.get("learned_failure_key") or "")
        catalog=str(d.get("catalog_fingerprint") or "")
        if not original: reasons.append("original_learned_proposal_id_required")
        if len(recipe_fp)!=64: reasons.append("learned_recipe_fingerprint_required")
        if not failure: reasons.append("learned_failure_key_required")
        if len(catalog)!=64: reasons.append("catalog_fingerprint_required")
        if prop.get("reviewed_outcome_binding_applied") is not True: reasons.append("reviewed_outcome_binding_required")
        if prop.get("source")!="verified_outcome_learning_reviewed_binding": reasons.append("reviewed_outcome_binding_source_required")
        if prop.get("executable") is True: reasons.append("proposal_must_be_advisory")
        if str(prop.get("original_learned_proposal_id") or "")!=original: reasons.append("learned_proposal_lineage_mismatch")
        if str(prop.get("reviewed_outcome_binding_recipe_fingerprint") or "")!=recipe_fp: reasons.append("learned_recipe_lineage_mismatch")
        if str(prop.get("reviewed_outcome_binding_failure_key") or "")!=failure: reasons.append("learned_failure_lineage_mismatch")
        sealed=str(recipe.get("proposal_id") or "")
        if str(prop.get("proposal_id") or "")!=sealed: reasons.append("proposal_recipe_id_mismatch")
        if str(plan.get("proposal_id") or "")!=sealed: reasons.append("plan_recipe_id_mismatch")
        rf=tuple(sorted(dict.fromkeys(cls._safe(x) for x in recipe.get("touched_files") or [])))
        pf=tuple(sorted(dict.fromkeys(cls._safe(x) for x in plan.get("touched_files") or [])))
        rt=tuple(sorted(dict.fromkeys(map(str,recipe.get("required_tests") or []))))
        pt=tuple(sorted(dict.fromkeys(map(str,plan.get("required_tests") or []))))
        if rf!=pf: reasons.append("recipe_plan_files_mismatch")
        if rt!=pt: reasons.append("recipe_plan_tests_mismatch")
        snapshot=str(report.get("snapshot_fingerprint") or ""); planfp=str(report.get("plan_fingerprint") or "")
        if len(snapshot)!=64: reasons.append("snapshot_fingerprint_required")
        if len(planfp)!=64: reasons.append("plan_fingerprint_required")
        if not component_version: reasons.append("component_version_required")
        if reasons: raise OutcomePreflightProvenanceError("|".join(dict.fromkeys(reasons)))
        recipe_material={"proposal_id":sealed,"touched_files":list(rf),"required_tests":list(rt)}
        out={"schema_version":1,"component_version":str(component_version),"original_learned_proposal_id":original,
             "learned_recipe_fingerprint":recipe_fp,"learned_failure_key":failure,"sealed_recipe_proposal_id":sealed,
             "catalog_fingerprint":catalog,"sealed_recipe_fingerprint":_sha(_c(recipe_material)),
             "snapshot_fingerprint":snapshot,"plan_fingerprint":planfp,"touched_files":list(rf),"required_tests":list(rt),
             "preflight_ready_to_stage":bool(report.get("ready_to_stage")),
             "execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        out["provenance_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(r):
        r=dict(r or {}); reasons=[]; exp=str(r.get("provenance_fingerprint") or ""); m=dict(r); m.pop("provenance_fingerprint",None)
        if len(exp)!=64: reasons.append("provenance_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("provenance_fingerprint_mismatch")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
