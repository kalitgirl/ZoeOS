from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

from .distinct_recurrence_promotion_packet import DistinctRecurrencePromotionPacket

class DistinctRecurrencePromotionResultError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v):
    return hashlib.sha256(v).hexdigest()

class DistinctRecurrencePromotionResultRecorder:
    """
    Record factual trusted-promoter observations against an exact v0.90 packet.

    This recorder performs no push, merge, release, or promotion. It only seals
    observations supplied by a trusted promoter.
    """

    @staticmethod
    def verify_packet(packet):
        return tuple(
            DistinctRecurrencePromotionPacket.verify(packet).reasons
        )

    def build(
        self,
        packet,
        *,
        promoter_id,
        expected_head_commit,
        observed_ref_after,
        check_results,
        artifact_observed,
        release_observed,
        component_version,
    ):
        p=dict(packet or {})
        reasons=list(self.verify_packet(p))

        promoter=str(promoter_id or "").strip()
        expected=str(expected_head_commit or "").strip()
        observed=str(observed_ref_after or "").strip()

        if not promoter: reasons.append("promoter_id_required")
        if not expected: reasons.append("expected_head_commit_required")
        if not observed: reasons.append("observed_ref_after_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        required=tuple(p.get("required_trusted_promoter_checks") or [])
        supplied={}
        for raw in check_results or []:
            item=dict(raw or {})
            cid=str(item.get("check_id") or "").strip()
            status=str(item.get("status") or "").strip()
            if not cid:
                reasons.append("check_id_required")
                continue
            if cid in supplied:
                reasons.append("duplicate_check_result:"+cid)
                continue
            if cid not in required:
                reasons.append("undeclared_check_result:"+cid)
            if status not in {"passed","failed","not_run"}:
                reasons.append("invalid_check_status:"+cid)
            supplied[cid]={"check_id":cid,"status":status}

        for cid in required:
            if cid not in supplied:
                reasons.append("missing_check_result:"+cid)

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise DistinctRecurrencePromotionResultError("|".join(reasons))

        ordered=[supplied[cid] for cid in required]
        success=(
            bool(required)
            and all(x["status"]=="passed" for x in ordered)
            and observed==expected
            and artifact_observed is True
            and release_observed is True
        )

        result={
            "schema_version":1,
            "component_version":str(component_version),
            "packet_fingerprint":p["packet_fingerprint"],
            "review_fingerprint":p["review_fingerprint"],
            "request_fingerprint":p["request_fingerprint"],
            "validation_result_fingerprint":p["validation_result_fingerprint"],
            "distinct_recurrence_provenance_bound":True,
            "distinct_recurrence_provenance_fingerprint":
                p["distinct_recurrence_provenance_fingerprint"],
            "learned_recipe_fingerprint":p["learned_recipe_fingerprint"],
            "distinct_outcome_count":int(p["distinct_outcome_count"]),
            "promoter_id":promoter,
            "expected_head_commit":expected,
            "observed_ref_after":observed,
            "required_promoter_checks":list(required),
            "check_results":ordered,
            "artifact_observed":bool(artifact_observed),
            "release_observed":bool(release_observed),
            "promotion_status":"succeeded" if success else "failed",
            "claims_promoted":success,
            "merge_authority":False,
            "promotion_authority":False,
        }
        result["outcome_fingerprint"]=_sha(_c(result))
        return result

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        exp=str(r.get("outcome_fingerprint") or "")
        m=dict(r); m.pop("outcome_fingerprint",None)
        if len(exp)!=64:
            reasons.append("outcome_fingerprint_missing")
        elif _sha(_c(m))!=exp:
            reasons.append("outcome_fingerprint_mismatch")

        required=tuple(r.get("required_promoter_checks") or [])
        rows=list(r.get("check_results") or [])
        ids=tuple(str(x.get("check_id") or "") for x in rows)
        if ids!=required:
            reasons.append("promoter_check_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in rows)
        success=(
            bool(required)
            and len(statuses)==len(required)
            and all(x=="passed" for x in statuses)
            and r.get("observed_ref_after")==r.get("expected_head_commit")
            and r.get("artifact_observed") is True
            and r.get("release_observed") is True
        )
        if r.get("promotion_status")!=("succeeded" if success else "failed"):
            reasons.append("promotion_status_false_claim")
        if r.get("claims_promoted") is not success:
            reasons.append("claims_promoted_false_claim")

        if r.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append("distinct_recurrence_provenance_bound_required")
        if int(r.get("distinct_outcome_count") or 0)<2:
            reasons.append("minimum_distinct_recurrence_required")

        for k in (
            "packet_fingerprint","review_fingerprint","request_fingerprint",
            "validation_result_fingerprint","distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint"
        ):
            if len(str(r.get(k) or ""))!=64:
                reasons.append(k+"_required")

        for k in ("merge_authority","promotion_authority"):
            if r.get(k) is not False:
                reasons.append(k+"_must_be_false")

        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def learning_event(result):
        verification=DistinctRecurrencePromotionResultRecorder.verify(result)
        if not verification.ok:
            raise DistinctRecurrencePromotionResultError(
                "unverified_result_for_learning"
            )

        failed=[
            str(x.get("check_id") or "")
            for x in (result.get("check_results") or [])
            if x.get("status")!="passed"
        ]
        if result.get("observed_ref_after")!=result.get("expected_head_commit"):
            failed.append("promotion_ref_mismatch")
        if result.get("artifact_observed") is not True:
            failed.append("promotion_artifact_not_observed")
        if result.get("release_observed") is not True:
            failed.append("promotion_release_not_observed")

        return {
            "event_type":"distinct_recurrence_promotion_outcome",
            "outcome":result["promotion_status"],
            "failed_checks":sorted(dict.fromkeys(x for x in failed if x)),
            "packet_fingerprint":result["packet_fingerprint"],
            "distinct_recurrence_provenance_fingerprint":
                result["distinct_recurrence_provenance_fingerprint"],
            "learned_recipe_fingerprint":result["learned_recipe_fingerprint"],
            "distinct_outcome_count":result["distinct_outcome_count"],
            "outcome_fingerprint":result["outcome_fingerprint"],
            "advisory_only":True,
        }
