from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .ci_investigation_plan import CIInvestigationPlan
class CIInvestigationResultError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class CIInvestigationResult:
    ALLOWED_FINDING_STATUS={"confirmed","not_found","inconclusive"}
    def build(self,investigation_plan,observations,*,component_version):
        p=dict(investigation_plan or {}); rs=list(CIInvestigationPlan.verify(p).reasons); o=dict(observations or {})
        for k in ("commands_executed_by_component","files_modified_by_component","github_writes_performed_by_component"):
            if o.get(k) is not False: rs.append(k+"_must_be_false")
        rows=[]; seen=set()
        for raw in o.get("findings") or []:
            x=dict(raw or {}); fid=str(x.get("finding_id") or "").strip(); status=str(x.get("status") or "").strip(); evidence=str(x.get("evidence") or "").strip()
            if not fid: rs.append("finding_id_required"); continue
            if fid in seen: rs.append("duplicate_finding_id:"+fid); continue
            seen.add(fid)
            if status not in self.ALLOWED_FINDING_STATUS: rs.append("invalid_finding_status:"+fid)
            if not evidence: rs.append("finding_evidence_required:"+fid)
            rows.append({"finding_id":fid,"status":status,"evidence":evidence})
        if not rows: rs.append("at_least_one_finding_required")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise CIInvestigationResultError("|".join(rs))
        overall="inconclusive"
        if any(x["status"]=="confirmed" for x in rows): overall="confirmed_issue"
        elif all(x["status"]=="not_found" for x in rows): overall="no_issue_found"
        r={"schema_version":1,"component_version":str(component_version),"source":"ci_investigation_plan","investigation_plan_fingerprint":p["investigation_plan_fingerprint"],"review_binding_fingerprint":p["review_binding_fingerprint"],"planner_fingerprint":p["planner_fingerprint"],"summary_fingerprint":p["summary_fingerprint"],"proposal_fingerprint":p["proposal_fingerprint"],"trusted_investigation_catalog_fingerprint":p["trusted_investigation_catalog_fingerprint"],"investigation_id":p["investigation_id"],"failed_step":p["failed_step"],"findings":rows,"overall_finding":overall,"recommended_next_safe_action":"prepare_reviewable_fix_hypothesis" if overall=="confirmed_issue" else "request_more_observation" if overall=="inconclusive" else "close_investigation_without_change","recommended_next_safe_action_advisory_only":True,"observation_only":True,"commands_executed_by_component":False,"files_modified_by_component":False,"github_writes_performed_by_component":False,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        ident={"investigation_plan_fingerprint":r["investigation_plan_fingerprint"],"findings":rows,"overall_finding":overall}; r["dedupe_key"]=_sha(_c(ident)); r["investigation_result_fingerprint"]=_sha(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); rs=[]; fp=str(r.get("investigation_result_fingerprint") or ""); m=dict(r); m.pop("investigation_result_fingerprint",None)
        if r.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("investigation_result_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("investigation_result_fingerprint_mismatch")
        for k in ("investigation_plan_fingerprint","review_binding_fingerprint","planner_fingerprint","summary_fingerprint","proposal_fingerprint","trusted_investigation_catalog_fingerprint","dedupe_key"):
            if len(str(r.get(k) or ""))!=64: rs.append(k+"_required")
        findings=list(r.get("findings") or []); statuses=[str(x.get("status") or "") for x in findings]
        if not findings: rs.append("findings_required")
        if any(x not in CIInvestigationResult.ALLOWED_FINDING_STATUS for x in statuses): rs.append("invalid_finding_status")
        expected="inconclusive"
        if any(x=="confirmed" for x in statuses): expected="confirmed_issue"
        elif statuses and all(x=="not_found" for x in statuses): expected="no_issue_found"
        if r.get("overall_finding")!=expected: rs.append("overall_finding_false_claim")
        ident={"investigation_plan_fingerprint":r.get("investigation_plan_fingerprint"),"findings":findings,"overall_finding":r.get("overall_finding")}
        if len(str(r.get("dedupe_key") or ""))==64 and _sha(_c(ident))!=r["dedupe_key"]: rs.append("dedupe_key_mismatch")
        if r.get("recommended_next_safe_action_advisory_only") is not True: rs.append("next_safe_action_must_be_advisory")
        if r.get("observation_only") is not True: rs.append("observation_only_required")
        for k in ("commands_executed_by_component","files_modified_by_component","github_writes_performed_by_component","execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_modified_code","claims_executed","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if r.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
