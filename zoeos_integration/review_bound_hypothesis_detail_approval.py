from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
from .trusted_fix_hypothesis_detail import TrustedFixHypothesisDetail
class ReviewBoundHypothesisDetailApprovalError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ReviewBoundHypothesisDetailApproval:
    def build(self, detail, *, reviewer_id, decision, review_note="", component_version):
        d=dict(detail or {}); rs=list(TrustedFixHypothesisDetail.verify(d).reasons)
        reviewer=str(reviewer_id or "").strip()
        if not reviewer: rs.append("reviewer_id_required")
        if decision not in {"approved","rejected"}: rs.append("decision_must_be_approved_or_rejected")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise ReviewBoundHypothesisDetailApprovalError("|".join(rs))
        approved=decision=="approved"
        out={"schema_version":1,"component_version":str(component_version),"source":"trusted_fix_hypothesis_detail","hypothesis_detail_fingerprint":d["hypothesis_detail_fingerprint"],"review_binding_fingerprint":d["review_binding_fingerprint"],"planner_fingerprint":d["planner_fingerprint"],"summary_fingerprint":d["summary_fingerprint"],"proposal_fingerprint":d["proposal_fingerprint"],"trusted_hypothesis_catalog_fingerprint":d["trusted_hypothesis_catalog_fingerprint"],"proposal_id":d["proposal_id"],"finding_id":d["finding_id"],"hypothesis_id":d["hypothesis_id"],"reviewer_id":reviewer,"decision":decision,"review_note":str(review_note or ""),"approved_for_file_scope_proposal_preparation":approved,"file_scope_proposal_preparation_only":True,"review_required_before_any_file_scope_is_accepted":True,"review_required_before_any_code_change":True,"advisory_only":True,"commands":[],"touched_files":[],"patches":[],"write_actions":[],"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        out["detail_review_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(binding):
        b=dict(binding or {}); rs=[]; fp=str(b.get("detail_review_fingerprint") or ""); m=dict(b); m.pop("detail_review_fingerprint",None)
        if b.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("detail_review_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("detail_review_fingerprint_mismatch")
        for k in ("hypothesis_detail_fingerprint","review_binding_fingerprint","planner_fingerprint","summary_fingerprint","proposal_fingerprint","trusted_hypothesis_catalog_fingerprint"):
            if len(str(b.get(k) or ""))!=64: rs.append(k+"_required")
        if b.get("decision") not in {"approved","rejected"}: rs.append("invalid_decision")
        approved=b.get("decision")=="approved"
        if b.get("approved_for_file_scope_proposal_preparation") is not approved: rs.append("approval_state_mismatch")
        if b.get("file_scope_proposal_preparation_only") is not True: rs.append("file_scope_proposal_preparation_only_required")
        if b.get("review_required_before_any_file_scope_is_accepted") is not True: rs.append("file_scope_review_requirement_missing")
        if b.get("review_required_before_any_code_change") is not True: rs.append("code_change_review_requirement_missing")
        if b.get("advisory_only") is not True: rs.append("advisory_only_required")
        for k in ("commands","touched_files","patches","write_actions"):
            if list(b.get(k) or []): rs.append(k+"_must_be_empty")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_modified_code","claims_executed","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if b.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
