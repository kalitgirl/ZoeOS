from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

@dataclass(frozen=True)
class LearnedPromotionReadinessDecision:
    ready_for_reviewed_promotion:bool
    reasons:tuple[str,...]
    request_fingerprint:str|None
    result_fingerprint:str|None
    learned_preflight_provenance_fingerprint:str|None
    learned_recipe_fingerprint:str|None
    merge_authority:bool=False
    promotion_authority:bool=False
    def to_dict(self): return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class LearnedPromotionReadinessGate:
    @staticmethod
    def _verify_request(request):
        r=dict(request or {}); reasons=[]
        expected=str(r.get("request_fingerprint") or "")
        material=dict(r); material.pop("request_fingerprint",None)
        if len(expected)!=64: reasons.append("request_fingerprint_missing")
        elif _sha(_canonical(material))!=expected: reasons.append("request_fingerprint_mismatch")
        if r.get("learned_preflight_provenance_bound") is not True: reasons.append("request_learned_preflight_provenance_bound_required")
        if r.get("learned_stage_readiness_checked") is not True: reasons.append("request_learned_stage_readiness_checked_required")
        for key in ("learned_preflight_provenance_fingerprint","learned_recipe_fingerprint","catalog_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(r.get(key) or ""))!=64: reasons.append("request_"+key+"_required")
        for key in ("execution_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(key) is not False: reasons.append("request_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_result(result):
        r=dict(result or {}); reasons=[]
        expected=str(r.get("result_fingerprint") or "")
        material=dict(r); material.pop("result_fingerprint",None)
        if len(expected)!=64: reasons.append("result_fingerprint_missing")
        elif _sha(_canonical(material))!=expected: reasons.append("result_fingerprint_mismatch")
        required=tuple(r.get("required_test_ids") or [])
        results=list(r.get("test_results") or [])
        ids=tuple(str(x.get("test_id") or "") for x in results)
        if ids!=required: reasons.append("result_test_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in results)
        should_pass=bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses)
        if r.get("validation_status")!=("passed" if should_pass else "failed"): reasons.append("result_validation_status_false_claim")
        if r.get("all_required_tests_reported") is not True: reasons.append("result_all_required_tests_reported_must_be_true")
        if r.get("learned_preflight_provenance_bound") is not True: reasons.append("result_learned_preflight_provenance_bound_required")
        if r.get("learned_stage_readiness_checked") is not True: reasons.append("result_learned_stage_readiness_checked_required")
        for key in ("learned_preflight_provenance_fingerprint","learned_recipe_fingerprint","catalog_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(r.get(key) or ""))!=64: reasons.append("result_"+key+"_required")
        for key in ("claims_staged","claims_pushed","claims_merged","claims_promoted","merge_authority","promotion_authority"):
            if r.get(key) is not False: reasons.append("result_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def validate(self,request,result,*,current_baseline_commit=None):
        request=dict(request or {}); result=dict(result or {}); reasons=[]
        reasons.extend(self._verify_request(request)); reasons.extend(self._verify_result(result))
        request_fp=str(request.get("request_fingerprint") or "")
        if str(result.get("request_fingerprint") or "")!=request_fp: reasons.append("request_result_request_fingerprint_mismatch")
        if str(result.get("baseline_commit") or "")!=str(request.get("baseline_commit") or ""): reasons.append("request_result_baseline_mismatch")
        if current_baseline_commit is not None and str(current_baseline_commit)!=str(request.get("baseline_commit") or ""): reasons.append("current_baseline_commit_mismatch")
        for key,reason in (("target_branch","request_result_target_branch_mismatch"),("proposal_id","request_result_proposal_mismatch"),("snapshot_fingerprint","request_result_snapshot_mismatch"),("plan_fingerprint","request_result_plan_mismatch")):
            if str(result.get(key) or "")!=str(request.get(key) or ""): reasons.append(reason)
        if tuple(result.get("required_test_ids") or [])!=tuple(request.get("required_test_ids") or []): reasons.append("request_result_test_ids_mismatch")
        for key in ("learned_preflight_provenance_fingerprint","original_learned_proposal_id","learned_recipe_fingerprint","learned_failure_key","catalog_fingerprint","sealed_recipe_fingerprint"):
            if str(result.get(key) or "")!=str(request.get(key) or ""): reasons.append("request_result_"+key+"_mismatch")
        if result.get("validation_status")!="passed": reasons.append("validation_not_passed")
        reasons=tuple(dict.fromkeys(reasons))
        return LearnedPromotionReadinessDecision(
            ready_for_reviewed_promotion=not reasons,
            reasons=reasons,
            request_fingerprint=request_fp or None,
            result_fingerprint=str(result.get("result_fingerprint") or "") or None,
            learned_preflight_provenance_fingerprint=str(request.get("learned_preflight_provenance_fingerprint") or "") or None,
            learned_recipe_fingerprint=str(request.get("learned_recipe_fingerprint") or "") or None,
            merge_authority=False,
            promotion_authority=False,
        )

    @staticmethod
    def learning_event(decision):
        d=dict(decision.to_dict() if hasattr(decision,"to_dict") else decision or {})
        return {
            "event_type":"learned_promotion_readiness",
            "outcome":"ready" if d.get("ready_for_reviewed_promotion") else "blocked",
            "failed_checks":list(d.get("reasons") or []),
            "learned_recipe_fingerprint":d.get("learned_recipe_fingerprint"),
            "advisory_only":True,
        }
