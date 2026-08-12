from dataclasses import dataclass,asdict
import hashlib,json
from .promotion_review_record import SealedPromotionReview
class ProvenancePromotionReviewError(ValueError): pass
@dataclass(frozen=True)
class V:
 ok:bool; reasons:tuple[str,...]=()
 def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
class ProvenanceAwarePromotionReview:
 def __init__(self): self.base=SealedPromotionReview()
 def build(self,readiness_decision,*,reviewer_id,decision,reason_codes=()):
  r=dict(readiness_decision.to_dict() if hasattr(readiness_decision,"to_dict") else readiness_decision or {})
  base=dict(r.get("base_gate") or r)
  rec=self.base.build(base,reviewer_id=reviewer_id,decision=decision,reason_codes=reason_codes)
  if r.get("recipe_provenance_checked") is not True: return rec
  reasons=[]; lineage={}
  for k in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint"):
   v=str(r.get(k) or "")
   if len(v)!=64: reasons.append(k+"_required")
   lineage[k]=v
  if r.get("ready_for_reviewed_promotion")!=base.get("ready_for_reviewed_promotion"): reasons.append("wrapper_base_readiness_mismatch")
  if tuple(r.get("reasons") or ())!=tuple(base.get("reasons") or ()): reasons.append("wrapper_base_reasons_mismatch")
  if reasons: raise ProvenancePromotionReviewError("|".join(reasons))
  rec.pop("review_fingerprint",None)
  rec.update({"recipe_provenance_bound":True,"recipe_provenance_checked":True,**lineage})
  rec["review_fingerprint"]=hashlib.sha256(_c(rec)).hexdigest(); return rec
 @staticmethod
 def verify(rec):
  rec=dict(rec or {}); base=SealedPromotionReview.verify(rec); reasons=list(base.reasons)
  if rec.get("recipe_provenance_bound") is True:
   if rec.get("recipe_provenance_checked") is not True: reasons.append("recipe_provenance_checked_required")
   for k in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint"):
    if len(str(rec.get(k) or ""))!=64: reasons.append(k+"_required")
  elif rec.get("recipe_provenance_checked") is True: reasons.append("false_recipe_provenance_checked_claim")
  reasons=tuple(dict.fromkeys(reasons)); return V(not reasons,reasons)
 @staticmethod
 def learning_event(rec):
  v=ProvenanceAwarePromotionReview.verify(rec)
  if not v.ok: raise ProvenancePromotionReviewError("unverified_review_for_learning")
  e={"event_type":"promotion_review","outcome":rec["review_decision"],
     "failed_checks":list(rec["reason_codes"]) if rec["review_decision"]=="rejected" else [],
     "request_fingerprint":rec["request_fingerprint"],"result_fingerprint":rec["result_fingerprint"],
     "review_fingerprint":rec["review_fingerprint"],"advisory_only":True}
  if rec.get("recipe_provenance_bound") is True:
   e.update({"recipe_provenance_bound":True,"recipe_fingerprint":rec["recipe_fingerprint"]})
  return e
