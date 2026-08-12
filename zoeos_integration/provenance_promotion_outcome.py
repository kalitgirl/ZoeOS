from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .promotion_outcome import SealedPromotionOutcome
class ProvenancePromotionOutcomeError(ValueError): pass
@dataclass(frozen=True)
class ProvenancePromotionOutcomeVerification:
    ok:bool; reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ProvenanceAwarePromotionOutcome:
    def __init__(self): self.base=SealedPromotionOutcome()
    def build(self,packet,**kwargs):
        packet=dict(packet or {}); outcome=self.base.build(packet,**kwargs)
        if packet.get("recipe_provenance_bound") is not True:
            if packet.get("recipe_provenance_checked") is True: raise ProvenancePromotionOutcomeError("false_recipe_provenance_checked_claim")
            return outcome
        reasons=[]; lineage={}
        if packet.get("recipe_provenance_checked") is not True: reasons.append("recipe_provenance_checked_required")
        for key in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint","provenance_review_fingerprint"):
            value=str(packet.get(key) or ""); lineage[key]=value
            if len(value)!=64: reasons.append(key+"_required")
        if str(packet.get("provenance_review_fingerprint") or "")!=str(packet.get("review_fingerprint") or ""): reasons.append("provenance_review_fingerprint_mismatch")
        if reasons: raise ProvenancePromotionOutcomeError("|".join(dict.fromkeys(reasons)))
        outcome.pop("outcome_fingerprint",None); outcome.update({"recipe_provenance_bound":True,"recipe_provenance_checked":True,**lineage,"provenance_packet_fingerprint":packet["packet_fingerprint"]}); outcome["outcome_fingerprint"]=_sha(_c(outcome)); return outcome
    @staticmethod
    def verify(outcome):
        outcome=dict(outcome or {}); base=SealedPromotionOutcome.verify(outcome); reasons=list(base.reasons)
        if outcome.get("recipe_provenance_bound") is True:
            if outcome.get("recipe_provenance_checked") is not True: reasons.append("recipe_provenance_checked_required")
            for key in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint","provenance_staging_request_fingerprint","provenance_review_fingerprint","provenance_packet_fingerprint"):
                if len(str(outcome.get(key) or ""))!=64: reasons.append(key+"_required")
            if str(outcome.get("provenance_packet_fingerprint") or "")!=str(outcome.get("packet_fingerprint") or ""): reasons.append("provenance_packet_fingerprint_mismatch")
        elif outcome.get("recipe_provenance_checked") is True: reasons.append("false_recipe_provenance_checked_claim")
        reasons=tuple(dict.fromkeys(reasons)); return ProvenancePromotionOutcomeVerification(not reasons,reasons)
    @staticmethod
    def learning_event(outcome):
        v=ProvenanceAwarePromotionOutcome.verify(outcome)
        if not v.ok: raise ProvenancePromotionOutcomeError("unverified_outcome_for_learning")
        failed=[x["check_id"] for x in outcome.get("check_results") or [] if x.get("status")!="passed"]
        if outcome.get("observed_ref_after")!=outcome.get("expected_head_commit"): failed.append("promotion_ref_mismatch")
        if outcome.get("artifact_observed") is not True: failed.append("promotion_artifact_not_observed")
        if outcome.get("release_observed") is not True: failed.append("promotion_release_not_observed")
        e={"event_type":"trusted_promotion_outcome","outcome":outcome.get("promotion_status"),"failed_checks":sorted(dict.fromkeys(failed)),"packet_fingerprint":outcome.get("packet_fingerprint"),"outcome_fingerprint":outcome.get("outcome_fingerprint"),"advisory_only":True}
        if outcome.get("recipe_provenance_bound") is True: e.update({"recipe_provenance_bound":True,"recipe_fingerprint":outcome.get("recipe_fingerprint")})
        return e
