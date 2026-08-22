from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .recurring_investigation_finding_planner import RecurringInvestigationFindingPlanner

class ReviewBoundFixHypothesisApprovalError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class ReviewBoundFixHypothesisApproval:
    @staticmethod
    def _proposal_fingerprint(p): return _sha(_c(dict(p or {})))

    def build(self,planner_result,*,proposal_id,reviewer_id,decision,review_note="",component_version):
        r=dict(planner_result or {}); rs=list(RecurringInvestigationFindingPlanner.verify(r).reasons)
        wanted=str(proposal_id or "").strip(); reviewer=str(reviewer_id or "").strip()
        if not wanted: rs.append("proposal_id_required")
        if not reviewer: rs.append("reviewer_id_required")
        if decision not in {"approved","rejected"}: rs.append("decision_must_be_approved_or_rejected")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        matches=[dict(p) for p in (r.get("proposals") or []) if str(dict(p).get("proposal_id") or "")==wanted]
        if len(matches)!=1: rs.append("proposal_must_exist_exactly_once")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise ReviewBoundFixHypothesisApprovalError("|".join(rs))
        p=matches[0]
        if p.get("proposal_kind")!="review_fix_hypothesis_for_recurring_confirmed_investigation_finding": raise ReviewBoundFixHypothesisApprovalError("fix_hypothesis_proposal_kind_required")
        if p.get("required_review") is not True: raise ReviewBoundFixHypothesisApprovalError("proposal_review_required")
        if p.get("advisory_only") is not True: raise ReviewBoundFixHypothesisApprovalError("proposal_must_be_advisory")
        if p.get("executable") is not False: raise ReviewBoundFixHypothesisApprovalError("proposal_must_be_non_executable")
        if list(p.get("commands") or []): raise ReviewBoundFixHypothesisApprovalError("proposal_commands_must_be_empty")
        if list(p.get("touched_files") or []): raise ReviewBoundFixHypothesisApprovalError("proposal_touched_files_must_be_empty")
        approved=decision=="approved"
        b={"schema_version":1,"component_version":str(component_version),"source":"recurring_investigation_finding_planner",
           "planner_fingerprint":r["planner_fingerprint"],"summary_fingerprint":r["summary_fingerprint"],
           "proposal_id":wanted,"proposal_fingerprint":self._proposal_fingerprint(p),"finding_id":p["finding_id"],
           "distinct_result_count":int(p["distinct_result_count"]),"investigation_ids":list(p.get("investigation_ids") or []),
           "plan_fingerprints":list(p.get("plan_fingerprints") or []),"latest_evidence":str(p.get("latest_evidence") or ""),
           "reviewer_id":reviewer,"decision":decision,"review_note":str(review_note or ""),
           "approved_for_hypothesis_detail_preparation":approved,"hypothesis_detail_preparation_only":True,
           "review_required_before_any_file_scope":True,"review_required_before_any_code_change":True,"advisory_only":True,
           "commands":[],"touched_files":[],"execution_authority":False,"staging_authority":False,"push_authority":False,
           "merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,
           "claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        b["review_binding_fingerprint"]=_sha(_c(b)); return b

    @staticmethod
    def verify(b):
        b=dict(b or {}); rs=[]; fp=str(b.get("review_binding_fingerprint") or ""); m=dict(b); m.pop("review_binding_fingerprint",None)
        if b.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("review_binding_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("review_binding_fingerprint_mismatch")
        for k in ("planner_fingerprint","summary_fingerprint","proposal_fingerprint"):
            if len(str(b.get(k) or ""))!=64: rs.append(k+"_required")
        if b.get("decision") not in {"approved","rejected"}: rs.append("invalid_decision")
        approved=b.get("decision")=="approved"
        if b.get("approved_for_hypothesis_detail_preparation") is not approved: rs.append("approval_state_mismatch")
        if b.get("hypothesis_detail_preparation_only") is not True: rs.append("hypothesis_detail_preparation_only_required")
        if b.get("review_required_before_any_file_scope") is not True: rs.append("file_scope_review_requirement_missing")
        if b.get("review_required_before_any_code_change") is not True: rs.append("code_change_review_requirement_missing")
        if b.get("advisory_only") is not True: rs.append("advisory_only_required")
        if list(b.get("commands") or []): rs.append("commands_must_be_empty")
        if list(b.get("touched_files") or []): rs.append("touched_files_must_be_empty")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_modified_code","claims_executed","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if b.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
