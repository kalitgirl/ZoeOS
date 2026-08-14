from dataclasses import dataclass,asdict
import hashlib,json
class OutcomePromotionReviewError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class OutcomePromotionReviewRecorder:
    def build(self,readiness,*,reviewer_id,decision,reason_codes=(),component_version):
        r=dict(readiness.to_dict() if hasattr(readiness,"to_dict") else readiness or {})
        reasons=[]; reviewer=str(reviewer_id or "").strip(); decision=str(decision or "").lower().strip()
        codes=tuple(sorted(dict.fromkeys(str(x).strip() for x in reason_codes if str(x).strip())))
        if not reviewer: reasons.append("reviewer_id_required")
        if decision not in {"approved","rejected"}: reasons.append("invalid_review_decision")
        if not component_version: reasons.append("component_version_required")
        ready=r.get("ready_for_reviewed_promotion") is True; rr=tuple(r.get("reasons") or ())
        if decision=="approved":
            if not ready: reasons.append("cannot_approve_blocked_readiness")
            if rr: reasons.append("cannot_approve_with_readiness_reasons")
        elif decision=="rejected" and not codes: reasons.append("rejection_reason_required")
        for k in ("request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(r.get(k) or ""))!=64: reasons.append("readiness_"+k+"_required")
        for k in ("merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append("readiness_"+k+"_must_be_false")
        if reasons: raise OutcomePromotionReviewError("|".join(dict.fromkeys(reasons)))
        out={"schema_version":1,"component_version":str(component_version),"reviewer_id":reviewer,"review_decision":decision,
             "reason_codes":list(codes),"ready_for_reviewed_promotion":ready,"readiness_reasons":list(rr),
             "request_fingerprint":r["request_fingerprint"],"result_fingerprint":r["result_fingerprint"],
             "outcome_preflight_provenance_bound":True,
             "outcome_preflight_provenance_fingerprint":r["outcome_preflight_provenance_fingerprint"],
             "learned_recipe_fingerprint":r["learned_recipe_fingerprint"],
             "claims_pushed":False,"claims_merged":False,"claims_promoted":False,
             "push_authority":False,"merge_authority":False,"promotion_authority":False}
        out["review_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(record):
        r=dict(record or {}); reasons=[]; exp=str(r.get("review_fingerprint") or ""); m=dict(r); m.pop("review_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if r.get("review_decision") not in {"approved","rejected"}: reasons.append("invalid_review_decision")
        if len(exp)!=64: reasons.append("review_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("review_fingerprint_mismatch")
        if r.get("review_decision")=="approved":
            if r.get("ready_for_reviewed_promotion") is not True: reasons.append("approved_without_readiness")
            if r.get("readiness_reasons"): reasons.append("approved_with_readiness_reasons")
        if r.get("review_decision")=="rejected" and not r.get("reason_codes"): reasons.append("rejection_reason_required")
        if r.get("outcome_preflight_provenance_bound") is not True: reasons.append("outcome_preflight_provenance_bound_required")
        for k in ("request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(r.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("claims_pushed","claims_merged","claims_promoted","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
    @staticmethod
    def learning_event(record):
        v=OutcomePromotionReviewRecorder.verify(record)
        if not v.ok: raise OutcomePromotionReviewError("unverified_review_for_learning")
        return {"event_type":"outcome_promotion_review","outcome":record["review_decision"],
                "failed_checks":list(record["reason_codes"]) if record["review_decision"]=="rejected" else [],
                "outcome_preflight_provenance_fingerprint":record["outcome_preflight_provenance_fingerprint"],
                "learned_recipe_fingerprint":record["learned_recipe_fingerprint"],
                "review_fingerprint":record["review_fingerprint"],"advisory_only":True}
