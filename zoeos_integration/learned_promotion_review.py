from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class LearnedPromotionReviewError(ValueError):
    pass

@dataclass(frozen=True)
class LearnedPromotionReviewVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class LearnedPromotionReviewRecorder:
    """Seal a review decision for a learned-lineage promotion-readiness result."""

    def build(self,readiness_decision,*,reviewer_id,decision,reason_codes=(),component_version):
        r=dict(readiness_decision.to_dict() if hasattr(readiness_decision,"to_dict") else readiness_decision or {})
        reasons=[]
        reviewer=str(reviewer_id or "").strip()
        review_decision=str(decision or "").strip().lower()
        codes=tuple(sorted(dict.fromkeys(str(x).strip() for x in reason_codes if str(x).strip())))

        if not reviewer: reasons.append("reviewer_id_required")
        if review_decision not in {"approved","rejected"}: reasons.append("invalid_review_decision")
        if not str(component_version or ""): reasons.append("component_version_required")

        ready=r.get("ready_for_reviewed_promotion") is True
        readiness_reasons=tuple(r.get("reasons") or ())

        if review_decision=="approved":
            if not ready: reasons.append("cannot_approve_blocked_readiness")
            if readiness_reasons: reasons.append("cannot_approve_with_readiness_reasons")
        elif review_decision=="rejected" and not codes:
            reasons.append("rejection_reason_required")

        if r.get("merge_authority") is not False:
            reasons.append("readiness_merge_authority_must_be_false")
        if r.get("promotion_authority") is not False:
            reasons.append("readiness_promotion_authority_must_be_false")

        for key in (
            "request_fingerprint","result_fingerprint",
            "learned_preflight_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(r.get(key) or ""))!=64:
                reasons.append("readiness_"+key+"_required")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise LearnedPromotionReviewError("|".join(reasons))

        out={
            "schema_version":1,
            "component_version":str(component_version),
            "reviewer_id":reviewer,
            "review_decision":review_decision,
            "reason_codes":list(codes),
            "ready_for_reviewed_promotion":ready,
            "readiness_reasons":list(readiness_reasons),
            "request_fingerprint":r["request_fingerprint"],
            "result_fingerprint":r["result_fingerprint"],
            "learned_preflight_provenance_bound":True,
            "learned_preflight_provenance_fingerprint":
                r["learned_preflight_provenance_fingerprint"],
            "learned_recipe_fingerprint":r["learned_recipe_fingerprint"],
            "claims_pushed":False,
            "claims_merged":False,
            "claims_promoted":False,
            "push_authority":False,
            "merge_authority":False,
            "promotion_authority":False,
        }
        out["review_fingerprint"]=_sha(_canonical(out))
        return out

    @staticmethod
    def verify(record):
        r=dict(record or {})
        reasons=[]
        expected=str(r.get("review_fingerprint") or "")
        material=dict(r); material.pop("review_fingerprint",None)

        if r.get("schema_version")!=1: reasons.append("schema_version")
        if r.get("review_decision") not in {"approved","rejected"}:
            reasons.append("invalid_review_decision")
        if len(expected)!=64:
            reasons.append("review_fingerprint_missing")
        elif _sha(_canonical(material))!=expected:
            reasons.append("review_fingerprint_mismatch")

        if r.get("review_decision")=="approved":
            if r.get("ready_for_reviewed_promotion") is not True:
                reasons.append("approved_without_readiness")
            if r.get("readiness_reasons"):
                reasons.append("approved_with_readiness_reasons")
        if r.get("review_decision")=="rejected" and not r.get("reason_codes"):
            reasons.append("rejection_reason_required")

        if r.get("learned_preflight_provenance_bound") is not True:
            reasons.append("learned_preflight_provenance_bound_required")
        for key in (
            "request_fingerprint","result_fingerprint",
            "learned_preflight_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(r.get(key) or ""))!=64:
                reasons.append(key+"_required")

        for key in (
            "claims_pushed","claims_merged","claims_promoted",
            "push_authority","merge_authority","promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return LearnedPromotionReviewVerification(
            not reasons,tuple(dict.fromkeys(reasons))
        )

    @staticmethod
    def learning_event(record):
        verification=LearnedPromotionReviewRecorder.verify(record)
        if not verification.ok:
            raise LearnedPromotionReviewError("unverified_review_for_learning")
        return {
            "event_type":"learned_promotion_review",
            "outcome":record["review_decision"],
            "failed_checks":
                list(record["reason_codes"])
                if record["review_decision"]=="rejected"
                else [],
            "learned_recipe_fingerprint":record["learned_recipe_fingerprint"],
            "review_fingerprint":record["review_fingerprint"],
            "advisory_only":True,
        }
