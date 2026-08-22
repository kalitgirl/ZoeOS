from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

@dataclass(frozen=True)
class OutcomePromotionReadinessDecision:
    ready_for_reviewed_promotion:bool
    reasons:tuple[str,...]
    request_fingerprint:str|None
    result_fingerprint:str|None
    outcome_preflight_provenance_fingerprint:str|None
    learned_recipe_fingerprint:str|None
    merge_authority:bool=False
    promotion_authority:bool=False
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class OutcomePromotionReadinessGate:
    @staticmethod
    def _verify_request(r):
        r=dict(r or {}); reasons=[]
        exp=str(r.get("request_fingerprint") or "")
        m=dict(r); m.pop("request_fingerprint",None)
        if len(exp)!=64: reasons.append("request_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("request_fingerprint_mismatch")
        if r.get("outcome_preflight_provenance_bound") is not True:
            reasons.append("request_outcome_preflight_provenance_bound_required")
        if r.get("outcome_stage_readiness_checked") is not True:
            reasons.append("request_outcome_stage_readiness_checked_required")
        for key in (
            "outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint",
            "catalog_fingerprint","sealed_recipe_fingerprint",
            "snapshot_fingerprint","plan_fingerprint",
        ):
            if len(str(r.get(key) or ""))!=64:
                reasons.append("request_"+key+"_required")
        for key in ("execution_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(key) is not False:
                reasons.append("request_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_result(r):
        r=dict(r or {}); reasons=[]
        exp=str(r.get("result_fingerprint") or "")
        m=dict(r); m.pop("result_fingerprint",None)
        if len(exp)!=64: reasons.append("result_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("result_fingerprint_mismatch")
        required=tuple(r.get("required_test_ids") or [])
        results=list(r.get("test_results") or [])
        ids=tuple(str(x.get("test_id") or "") for x in results)
        if ids!=required: reasons.append("result_test_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in results)
        should=bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses)
        if r.get("validation_status")!=("passed" if should else "failed"):
            reasons.append("result_validation_status_false_claim")
        if r.get("all_required_tests_reported") is not True:
            reasons.append("result_all_required_tests_reported_required")
        if r.get("outcome_preflight_provenance_bound") is not True:
            reasons.append("result_outcome_preflight_provenance_bound_required")
        if r.get("outcome_stage_readiness_checked") is not True:
            reasons.append("result_outcome_stage_readiness_checked_required")
        for key in (
            "outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint",
            "catalog_fingerprint","sealed_recipe_fingerprint",
            "snapshot_fingerprint","plan_fingerprint",
        ):
            if len(str(r.get(key) or ""))!=64:
                reasons.append("result_"+key+"_required")
        for key in (
            "claims_staged","claims_pushed","claims_merged","claims_promoted",
            "merge_authority","promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append("result_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def validate(self,request,result,*,current_baseline_commit=None):
        request=dict(request or {}); result=dict(result or {})
        reasons=list(self._verify_request(request))+list(self._verify_result(result))
        reqfp=str(request.get("request_fingerprint") or "")
        if str(result.get("request_fingerprint") or "")!=reqfp:
            reasons.append("request_result_request_fingerprint_mismatch")
        if str(result.get("baseline_commit") or "")!=str(request.get("baseline_commit") or ""):
            reasons.append("request_result_baseline_mismatch")
        if current_baseline_commit is not None and str(current_baseline_commit)!=str(request.get("baseline_commit") or ""):
            reasons.append("current_baseline_commit_mismatch")
        for key,reason in (
            ("target_branch","request_result_target_branch_mismatch"),
            ("proposal_id","request_result_proposal_mismatch"),
            ("snapshot_fingerprint","request_result_snapshot_mismatch"),
            ("plan_fingerprint","request_result_plan_mismatch"),
        ):
            if str(result.get(key) or "")!=str(request.get(key) or ""):
                reasons.append(reason)
        if tuple(result.get("required_test_ids") or [])!=tuple(request.get("required_test_ids") or []):
            reasons.append("request_result_test_ids_mismatch")
        for key in (
            "outcome_preflight_provenance_fingerprint",
            "original_learned_proposal_id","learned_recipe_fingerprint",
            "learned_failure_key","catalog_fingerprint","sealed_recipe_fingerprint",
        ):
            if str(result.get(key) or "")!=str(request.get(key) or ""):
                reasons.append("request_result_"+key+"_mismatch")
        if result.get("validation_status")!="passed":
            reasons.append("validation_not_passed")
        reasons=tuple(dict.fromkeys(reasons))
        return OutcomePromotionReadinessDecision(
            ready_for_reviewed_promotion=not reasons,
            reasons=reasons,
            request_fingerprint=reqfp or None,
            result_fingerprint=str(result.get("result_fingerprint") or "") or None,
            outcome_preflight_provenance_fingerprint=
                str(request.get("outcome_preflight_provenance_fingerprint") or "") or None,
            learned_recipe_fingerprint=
                str(request.get("learned_recipe_fingerprint") or "") or None,
            merge_authority=False,
            promotion_authority=False,
        )
