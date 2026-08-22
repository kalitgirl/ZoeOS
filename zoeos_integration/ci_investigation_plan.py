from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
from .review_bound_ci_hardening_approval import ReviewBoundCIHardeningApproval
class CIInvestigationPlanError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class CIInvestigationPlan:
    @staticmethod
    def _rel(x):
        p=Path(str(x))
        if p.is_absolute() or ".." in p.parts: raise CIInvestigationPlanError("investigation_path_escape")
        s=p.as_posix()
        if not s or s==".": raise CIInvestigationPlanError("investigation_path_invalid")
        return s
    @staticmethod
    def _catalog_reasons(c):
        c=dict(c or {}); rs=[]; fp=str(c.get("catalog_fingerprint") or ""); m=dict(c); m.pop("catalog_fingerprint",None)
        if c.get("schema_version")!=1: rs.append("catalog_schema_version")
        if len(fp)!=64: rs.append("catalog_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("catalog_fingerprint_mismatch")
        if not isinstance(c.get("entries"),dict) or not c.get("entries"): rs.append("catalog_entries_required")
        for k in ("commands_allowed","arbitrary_paths_allowed","write_actions_allowed"):
            if c.get(k) is not False: rs.append("catalog_"+k+"_must_be_false")
        return tuple(dict.fromkeys(rs))
    def build(self,binding,catalog,*,component_version):
        b=dict(binding or {}); c=dict(catalog or {}); rs=list(ReviewBoundCIHardeningApproval.verify(b).reasons); rs.extend(self._catalog_reasons(c))
        if b.get("decision")!="approved": rs.append("review_decision_must_be_approved")
        if b.get("approved_for_investigation_plan_preparation") is not True: rs.append("investigation_plan_approval_required")
        step=str(b.get("failed_step") or ""); entry=dict((c.get("entries") or {}).get(step) or {})
        if not entry: rs.append("trusted_investigation_mapping_required")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise CIInvestigationPlanError("|".join(rs))
        iid=str(entry.get("investigation_id") or "").strip()
        if not iid: raise CIInvestigationPlanError("investigation_id_required")
        files=tuple(sorted(dict.fromkeys(self._rel(x) for x in (entry.get("inspect_files") or []))))
        arts=tuple(sorted(dict.fromkeys(str(x).strip() for x in (entry.get("inspect_artifacts") or []) if str(x).strip())))
        qs=tuple(str(x).strip() for x in (entry.get("review_questions") or []) if str(x).strip())
        if not files: raise CIInvestigationPlanError("inspect_files_required")
        if not qs: raise CIInvestigationPlanError("review_questions_required")
        if list(entry.get("commands") or []): raise CIInvestigationPlanError("investigation_commands_must_be_empty")
        if entry.get("write_actions_allowed") is not False: raise CIInvestigationPlanError("investigation_write_actions_allowed_must_be_false")
        p={"schema_version":1,"component_version":str(component_version),"source":"review_bound_ci_hardening_approval","review_binding_fingerprint":b["review_binding_fingerprint"],"planner_fingerprint":b["planner_fingerprint"],"summary_fingerprint":b["summary_fingerprint"],"proposal_fingerprint":b["proposal_fingerprint"],"proposal_id":b["proposal_id"],"lesson_key":b["lesson_key"],"failed_step":step,"distinct_run_count":int(b["distinct_run_count"]),"trusted_investigation_catalog_fingerprint":c["catalog_fingerprint"],"investigation_id":iid,"inspect_files":list(files),"inspect_artifacts":list(arts),"review_questions":list(qs),"plan_kind":"reviewable_ci_investigation","plan_only":True,"required_review":True,"advisory_only":True,"executable":False,"commands":[],"write_actions_allowed":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        p["investigation_plan_fingerprint"]=_sha(_c(p)); return p
    @staticmethod
    def verify(p):
        p=dict(p or {}); rs=[]; fp=str(p.get("investigation_plan_fingerprint") or ""); m=dict(p); m.pop("investigation_plan_fingerprint",None)
        if p.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("investigation_plan_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("investigation_plan_fingerprint_mismatch")
        for k in ("review_binding_fingerprint","planner_fingerprint","summary_fingerprint","proposal_fingerprint","trusted_investigation_catalog_fingerprint"):
            if len(str(p.get(k) or ""))!=64: rs.append(k+"_required")
        if p.get("plan_only") is not True: rs.append("plan_only_required")
        if p.get("required_review") is not True: rs.append("required_review_must_be_true")
        if p.get("advisory_only") is not True: rs.append("advisory_only_must_be_true")
        if p.get("executable") is not False: rs.append("executable_must_be_false")
        if list(p.get("commands") or []): rs.append("commands_must_be_empty")
        if p.get("write_actions_allowed") is not False: rs.append("write_actions_allowed_must_be_false")
        if not tuple(p.get("inspect_files") or []): rs.append("inspect_files_required")
        if not tuple(p.get("review_questions") or []): rs.append("review_questions_required")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_modified_code","claims_executed","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if p.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
