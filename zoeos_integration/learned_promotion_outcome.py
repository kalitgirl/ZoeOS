from __future__ import annotations

from dataclasses import dataclass,asdict
import hashlib,json

class LearnedPromotionOutcomeError(ValueError):
    pass

@dataclass(frozen=True)
class LearnedPromotionOutcomeVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class LearnedPromotionOutcomeRecorder:
    """Record factual observations after a trusted promotion attempt.

    This recorder never performs the promotion. A success claim is permitted
    only when the observed ref, artifact, release, and all declared promoter
    checks support it.
    """

    @staticmethod
    def verify_packet(packet):
        p=dict(packet or {})
        reasons=[]
        expected=str(p.get("packet_fingerprint") or "")
        material=dict(p)
        material.pop("packet_fingerprint",None)
        if p.get("schema_version")!=1:
            reasons.append("packet_schema_version")
        if len(expected)!=64:
            reasons.append("packet_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected:
            reasons.append("packet_fingerprint_mismatch")
        if p.get("learned_preflight_provenance_bound") is not True:
            reasons.append("learned_preflight_provenance_bound_required")
        for key in ("review_fingerprint","request_fingerprint","result_fingerprint","learned_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(p.get(key) or ""))!=64:
                reasons.append(key+"_required")
        for key in ("execution_authority","push_authority","merge_authority","promotion_authority","claims_pushed","claims_merged","claims_promoted"):
            if p.get(key) is not False:
                reasons.append("packet_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self,packet,*,promoter_id,observed_baseline_before,expected_head_commit,observed_ref_after,operation_results,artifact_name,artifact_sha256,artifact_observed,release_observed,component_version):
        p=dict(packet or {})
        reasons=list(self.verify_packet(p))
        promoter=str(promoter_id or "").strip()
        if not promoter:
            reasons.append("promoter_id_required")
        if not str(component_version or ""):
            reasons.append("component_version_required")
        baseline=str(p.get("baseline_commit") or "")
        observed_before=str(observed_baseline_before or "")
        if not baseline:
            reasons.append("packet_baseline_commit_required")
        elif observed_before!=baseline:
            reasons.append("baseline_changed_before_promotion")
        expected_head=str(expected_head_commit or "").strip()
        observed_after=str(observed_ref_after or "").strip()
        if not expected_head:
            reasons.append("expected_head_commit_required")
        if not observed_after:
            reasons.append("observed_ref_after_required")
        required=tuple(sorted(dict.fromkeys(str(x) for x in (p.get("required_trusted_promoter_checks") or []))))
        if not required:
            reasons.append("required_promoter_checks_missing")
        supplied={}
        for raw in operation_results or []:
            item=dict(raw or {})
            check_id=str(item.get("check_id") or "").strip()
            status=str(item.get("status") or "").strip()
            if not check_id:
                reasons.append("check_id_required")
                continue
            if check_id in supplied:
                reasons.append("duplicate_check_result:"+check_id)
                continue
            if check_id not in required:
                reasons.append("undeclared_check_result:"+check_id)
            if status not in {"passed","failed","not_run"}:
                reasons.append("invalid_check_status:"+check_id)
            supplied[check_id]={"check_id":check_id,"status":status}
        for check_id in required:
            if check_id not in supplied:
                reasons.append("missing_check_result:"+check_id)
        artifact_hash=str(artifact_sha256 or "")
        if artifact_observed is True and len(artifact_hash)!=64:
            reasons.append("artifact_sha256_required_when_observed")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise LearnedPromotionOutcomeError("|".join(reasons))
        ordered=[supplied[x] for x in required]
        all_checks_passed=all(x["status"]=="passed" for x in ordered)
        success=(bool(required) and all_checks_passed and observed_after==expected_head and artifact_observed is True and release_observed is True)
        outcome={
            "schema_version":1,
            "component_version":str(component_version),
            "packet_fingerprint":p["packet_fingerprint"],
            "review_fingerprint":p["review_fingerprint"],
            "request_fingerprint":p["request_fingerprint"],
            "result_fingerprint":p["result_fingerprint"],
            "learned_preflight_provenance_bound":True,
            "learned_preflight_provenance_fingerprint":p["learned_preflight_provenance_fingerprint"],
            "learned_recipe_fingerprint":p["learned_recipe_fingerprint"],
            "target_version":p.get("target_version"),
            "baseline_commit":baseline,
            "promoter_id":promoter,
            "observed_baseline_before":observed_before,
            "expected_head_commit":expected_head,
            "observed_ref_after":observed_after,
            "required_promoter_checks":list(required),
            "check_results":ordered,
            "artifact_name":str(artifact_name or ""),
            "artifact_sha256":artifact_hash,
            "artifact_observed":bool(artifact_observed),
            "release_observed":bool(release_observed),
            "promotion_status":"succeeded" if success else "failed",
            "claims_promoted":success,
            "merge_authority":False,
            "promotion_authority":False,
            "learning_advisory_only":True,
        }
        outcome["outcome_fingerprint"]=_sha256(_canonical(outcome))
        return outcome

    @staticmethod
    def verify(outcome):
        o=dict(outcome or {})
        reasons=[]
        expected=str(o.get("outcome_fingerprint") or "")
        material=dict(o)
        material.pop("outcome_fingerprint",None)
        if o.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(expected)!=64:
            reasons.append("outcome_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected:
            reasons.append("outcome_fingerprint_mismatch")
        required=tuple(o.get("required_promoter_checks") or [])
        results=list(o.get("check_results") or [])
        ids=tuple(str(x.get("check_id") or "") for x in results)
        if ids!=required:
            reasons.append("promoter_check_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in results)
        success=(bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses) and o.get("observed_ref_after")==o.get("expected_head_commit") and o.get("artifact_observed") is True and o.get("release_observed") is True)
        if o.get("promotion_status")!=("succeeded" if success else "failed"):
            reasons.append("promotion_status_false_claim")
        if o.get("claims_promoted") is not success:
            reasons.append("claims_promoted_false_claim")
        if o.get("learned_preflight_provenance_bound") is not True:
            reasons.append("learned_preflight_provenance_bound_required")
        for key in ("packet_fingerprint","review_fingerprint","request_fingerprint","result_fingerprint","learned_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(o.get(key) or ""))!=64:
                reasons.append(key+"_required")
        for key in ("merge_authority","promotion_authority"):
            if o.get(key) is not False:
                reasons.append(key+"_must_be_false")
        return LearnedPromotionOutcomeVerification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def learning_event(outcome):
        verification=LearnedPromotionOutcomeRecorder.verify(outcome)
        if not verification.ok:
            raise LearnedPromotionOutcomeError("unverified_outcome_for_learning")
        failed=[item["check_id"] for item in outcome.get("check_results") or [] if item.get("status")!="passed"]
        if outcome.get("observed_ref_after")!=outcome.get("expected_head_commit"):
            failed.append("promotion_ref_mismatch")
        if outcome.get("artifact_observed") is not True:
            failed.append("promotion_artifact_not_observed")
        if outcome.get("release_observed") is not True:
            failed.append("promotion_release_not_observed")
        return {
            "event_type":"learned_promotion_outcome",
            "outcome":outcome.get("promotion_status"),
            "failed_checks":sorted(dict.fromkeys(failed)),
            "packet_fingerprint":outcome.get("packet_fingerprint"),
            "learned_recipe_fingerprint":outcome.get("learned_recipe_fingerprint"),
            "outcome_fingerprint":outcome.get("outcome_fingerprint"),
            "advisory_only":True,
        }
