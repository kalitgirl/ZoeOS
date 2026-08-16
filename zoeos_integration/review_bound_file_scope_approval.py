from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
from .trusted_file_scope_proposal import TrustedFileScopeProposal
class ReviewBoundFileScopeApprovalError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ReviewBoundFileScopeApproval:
    @staticmethod
    def _rel(x):
        p=Path(str(x))
        if p.is_absolute() or ".." in p.parts: raise ReviewBoundFileScopeApprovalError("reviewed_scope_path_escape")
        s=p.as_posix()
        if not s or s==".": raise ReviewBoundFileScopeApprovalError("reviewed_scope_path_invalid")
        return s
    def build(self,proposal,*,reviewer_id,decision,review_note="",component_version):
        p=dict(proposal or {}); rs=list(TrustedFileScopeProposal.verify(p).reasons)
        reviewer=str(reviewer_id or "").strip()
        if not reviewer: rs.append("reviewer_id_required")
        if decision not in {"approved","rejected"}: rs.append("decision_must_be_approved_or_rejected")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        files=tuple(sorted(dict.fromkeys(self._rel(x) for x in (p.get("candidate_files") or []))))
        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (p.get("required_test_ids") or []) if str(x).strip())))
        if not files: rs.append("candidate_files_required")
        if not tests: rs.append("required_test_ids_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise ReviewBoundFileScopeApprovalError("|".join(rs))
        approved=decision=="approved"
        b={
          "schema_version":1,"component_version":str(component_version),"source":"trusted_file_scope_proposal",
          "file_scope_proposal_fingerprint":p["file_scope_proposal_fingerprint"],"detail_review_fingerprint":p["detail_review_fingerprint"],
          "hypothesis_detail_fingerprint":p["hypothesis_detail_fingerprint"],"review_binding_fingerprint":p["review_binding_fingerprint"],
          "planner_fingerprint":p["planner_fingerprint"],"summary_fingerprint":p["summary_fingerprint"],"proposal_fingerprint":p["proposal_fingerprint"],
          "trusted_scope_catalog_fingerprint":p["trusted_scope_catalog_fingerprint"],"finding_id":p["finding_id"],"hypothesis_id":p["hypothesis_id"],"scope_id":p["scope_id"],
          "approved_candidate_files":list(files),"approved_required_test_ids":list(tests),"scope_rationale":str(p.get("scope_rationale") or ""),
          "reviewer_id":reviewer,"decision":decision,"review_note":str(review_note or ""),"approved_for_change_plan_preparation":approved,
          "change_plan_preparation_only":True,"scope_is_frozen":True,"review_required_before_any_code_change":True,"advisory_only":True,
          "commands":[],"patches":[],"write_actions":[],"claims_files_modified":False,"execution_authority":False,"staging_authority":False,
          "push_authority":False,"merge_authority":False,"promotion_authority":False}
        b["scope_review_fingerprint"]=_sha(_c(b)); return b
    @staticmethod
    def verify(b):
        b=dict(b or {}); rs=[]; fp=str(b.get("scope_review_fingerprint") or ""); m=dict(b); m.pop("scope_review_fingerprint",None)
        if b.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("scope_review_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("scope_review_fingerprint_mismatch")
        for k in ("file_scope_proposal_fingerprint","detail_review_fingerprint","hypothesis_detail_fingerprint","review_binding_fingerprint","planner_fingerprint","summary_fingerprint","proposal_fingerprint","trusted_scope_catalog_fingerprint"):
            if len(str(b.get(k) or ""))!=64: rs.append(k+"_required")
        if b.get("decision") not in {"approved","rejected"}: rs.append("invalid_decision")
        if b.get("approved_for_change_plan_preparation") is not (b.get("decision")=="approved"): rs.append("approval_state_mismatch")
        if b.get("change_plan_preparation_only") is not True: rs.append("change_plan_preparation_only_required")
        if b.get("scope_is_frozen") is not True: rs.append("scope_must_be_frozen")
        if b.get("review_required_before_any_code_change") is not True: rs.append("code_change_review_required")
        if b.get("advisory_only") is not True: rs.append("advisory_only_required")
        if not tuple(b.get("approved_candidate_files") or []): rs.append("approved_candidate_files_required")
        if not tuple(b.get("approved_required_test_ids") or []): rs.append("approved_required_test_ids_required")
        for k in ("commands","patches","write_actions"):
            if list(b.get(k) or []): rs.append(k+"_must_be_empty")
        if b.get("claims_files_modified") is not False: rs.append("claims_files_modified_must_be_false")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if b.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
