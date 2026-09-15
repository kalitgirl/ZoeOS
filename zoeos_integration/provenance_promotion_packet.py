from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .promotion_packet import SealedPromotionPacket

class ProvenancePromotionPacketError(ValueError): pass

@dataclass(frozen=True)
class ProvenancePromotionPacketVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class ProvenanceAwarePromotionPacket:
    def __init__(self): self.base=SealedPromotionPacket()

    def build(self,review_record,*,current_baseline_commit,target_version):
        review=dict(review_record or {})
        packet=self.base.build(review,current_baseline_commit=current_baseline_commit,target_version=target_version)

        if review.get("recipe_provenance_bound") is not True:
            if review.get("recipe_provenance_checked") is True:
                raise ProvenancePromotionPacketError("false_recipe_provenance_checked_claim")
            return packet

        reasons=[]
        if review.get("recipe_provenance_checked") is not True:
            reasons.append("recipe_provenance_checked_required")

        lineage={}
        for key in (
            "recipe_provenance_fingerprint","recipe_catalog_fingerprint",
            "recipe_fingerprint","provenance_staging_request_fingerprint",
        ):
            value=str(review.get(key) or "")
            if len(value)!=64: reasons.append(key+"_required")
            lineage[key]=value

        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ProvenancePromotionPacketError("|".join(reasons))

        packet.pop("packet_fingerprint",None)
        packet.update({
            "recipe_provenance_bound":True,
            "recipe_provenance_checked":True,
            **lineage,
            "provenance_review_fingerprint":review["review_fingerprint"],
        })
        packet["packet_fingerprint"]=_sha(_c(packet))
        return packet

    @staticmethod
    def verify(packet):
        packet=dict(packet or {})
        base=SealedPromotionPacket.verify(packet)
        reasons=list(base.reasons)
        if packet.get("recipe_provenance_bound") is True:
            if packet.get("recipe_provenance_checked") is not True:
                reasons.append("recipe_provenance_checked_required")
            for key in (
                "recipe_provenance_fingerprint","recipe_catalog_fingerprint",
                "recipe_fingerprint","provenance_staging_request_fingerprint",
                "provenance_review_fingerprint",
            ):
                if len(str(packet.get(key) or ""))!=64:
                    reasons.append(key+"_required")
            if str(packet.get("provenance_review_fingerprint") or "") != str(packet.get("review_fingerprint") or ""):
                reasons.append("provenance_review_fingerprint_mismatch")
        elif packet.get("recipe_provenance_checked") is True:
            reasons.append("false_recipe_provenance_checked_claim")
        reasons=tuple(dict.fromkeys(reasons))
        return ProvenancePromotionPacketVerification(not reasons,reasons)

    @staticmethod
    def learning_event_from_error(error):
        reasons=tuple(sorted(dict.fromkeys(
            part.split(":",1)[0] for part in str(error or "").split("|") if part
        )))
        return {"event_type":"provenance_promotion_packet_blocked","failed_checks":list(reasons),"advisory_only":True}
