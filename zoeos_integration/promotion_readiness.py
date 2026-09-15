from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

SCHEMA_VERSION=1

@dataclass(frozen=True)
class PromotionReadinessDecision:
    ready_for_reviewed_promotion:bool
    reasons:tuple[str,...]
    request_fingerprint:str|None
    result_fingerprint:str|None
    baseline_commit:str|None
    target_branch:str|None
    required_test_ids:tuple[str,...]
    merge_authority:bool=False
    promotion_authority:bool=False
    def to_dict(self): return asdict(self)

def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class PromotionReadinessGate:
    """Advisory-only coherence gate for v0.32 request + v0.33 validation result."""
    @staticmethod
    def _verify_request(request):
        request=dict(request or {})
        reasons=[]
        expected=request.get("request_fingerprint")
        material=dict(request); material.pop("request_fingerprint",None)
        if request.get("schema_version")!=1: reasons.append("request_schema_version")
        if not isinstance(expected,str) or len(expected)!=64:
            reasons.append("request_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected:
            reasons.append("request_fingerprint_mismatch")
        for key in ("execution_authority","push_authority","merge_authority","promotion_authority"):
            if request.get(key) is not False:
                reasons.append("request_"+key+"_must_be_false")
        if not request.get("required_test_ids"):
            reasons.append("request_required_tests_missing")
        return tuple(reasons)

    @staticmethod
    def _verify_result(result):
        result=dict(result or {})
        reasons=[]
        expected=result.get("result_fingerprint")
        material=dict(result); material.pop("result_fingerprint",None)
        if result.get("schema_version")!=1: reasons.append("result_schema_version")
        if not isinstance(expected,str) or len(expected)!=64:
            reasons.append("result_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected:
            reasons.append("result_fingerprint_mismatch")
        required=tuple(result.get("required_test_ids") or ())
        test_results=list(result.get("test_results") or [])
        ids=tuple(str(x.get("test_id") or "") for x in test_results)
        if ids!=required: reasons.append("result_test_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in test_results)
        if any(x not in ("passed","failed") for x in statuses): reasons.append("result_invalid_test_status")
        should_pass=bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses)
        if result.get("validation_status")!=("passed" if should_pass else "failed"):
            reasons.append("result_validation_status_false_claim")
        if result.get("all_required_tests_reported") is not True:
            reasons.append("result_all_required_tests_reported_must_be_true")
        for key in ("claims_staged","claims_pushed","claims_merged","claims_promoted","merge_authority","promotion_authority"):
            if result.get(key) is not False:
                reasons.append("result_"+key+"_must_be_false")
        return tuple(reasons)

    def validate(self,request,result,*,current_baseline_commit=None):
        request=dict(request or {}); result=dict(result or {})
        reasons=[]
        reasons.extend(self._verify_request(request))
        reasons.extend(self._verify_result(result))
        request_fp=str(request.get("request_fingerprint") or "")
        if not request_fp or str(result.get("request_fingerprint") or "")!=request_fp:
            reasons.append("request_result_fingerprint_mismatch")
        request_baseline=str(request.get("baseline_commit") or "")
        if not request_baseline or str(result.get("baseline_commit") or "")!=request_baseline:
            reasons.append("request_result_baseline_mismatch")
        if current_baseline_commit is not None and str(current_baseline_commit)!=request_baseline:
            reasons.append("current_baseline_commit_mismatch")
        request_branch=str(request.get("target_branch") or "")
        if not request_branch or str(result.get("target_branch") or "")!=request_branch:
            reasons.append("request_result_target_branch_mismatch")
        request_tests=tuple(request.get("required_test_ids") or ())
        if tuple(result.get("required_test_ids") or ())!=request_tests:
            reasons.append("request_result_test_ids_mismatch")
        if result.get("validation_status")!="passed":
            reasons.append("validation_not_passed")
        reasons=tuple(dict.fromkeys(reasons))
        return PromotionReadinessDecision(
            ready_for_reviewed_promotion=not reasons,
            reasons=reasons,
            request_fingerprint=request_fp or None,
            result_fingerprint=result.get("result_fingerprint"),
            baseline_commit=request_baseline or None,
            target_branch=request_branch or None,
            required_test_ids=request_tests,
            merge_authority=False,
            promotion_authority=False,
        )

    @staticmethod
    def learning_event(decision):
        decision=dict(decision.to_dict() if hasattr(decision,"to_dict") else decision or {})
        return {
            "event_type":"promotion_readiness",
            "outcome":"ready" if decision.get("ready_for_reviewed_promotion") else "blocked",
            "failed_checks":list(decision.get("reasons") or []),
            "request_fingerprint":decision.get("request_fingerprint"),
            "result_fingerprint":decision.get("result_fingerprint"),
            "advisory_only":True,
        }
