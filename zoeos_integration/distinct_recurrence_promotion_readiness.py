from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

@dataclass(frozen=True)
class DistinctRecurrencePromotionReadinessDecision:
    ready_for_reviewed_promotion: bool
    reasons: tuple[str, ...]
    request_fingerprint: str | None
    validation_result_fingerprint: str | None
    distinct_recurrence_provenance_fingerprint: str | None
    learned_recipe_fingerprint: str | None
    distinct_outcome_count: int
    merge_authority: bool = False
    promotion_authority: bool = False
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class DistinctRecurrencePromotionReadinessGate:
    @staticmethod
    def _verify_request(r):
        r=dict(r or {}); reasons=[]
        exp=str(r.get("request_fingerprint") or ""); m=dict(r); m.pop("request_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("request_schema_version")
        if len(exp)!=64: reasons.append("request_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("request_fingerprint_mismatch")
        if r.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append("request_distinct_recurrence_provenance_bound_required")
        if r.get("distinct_recurrence_stage_readiness_checked") is not True:
            reasons.append("request_stage_readiness_checked_required")
        if r.get("dedupe_contract")!="outcome_fingerprint":
            reasons.append("request_dedupe_contract_required")
        src=tuple(str(x) for x in (r.get("source_outcome_fingerprints") or []))
        if len(src)!=len(set(src)): reasons.append("request_duplicate_source_outcome_fingerprint")
        if int(r.get("distinct_outcome_count") or 0)!=len(src): reasons.append("request_distinct_outcome_count_mismatch")
        minimum=max(2,int(r.get("minimum_distinct_outcomes") or 2))
        if len(src)<minimum: reasons.append("request_insufficient_distinct_recurrence")
        for key in ("evidence_fingerprint","distinct_recurrence_provenance_fingerprint","learning_ledger_tip_hash","learned_recipe_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(r.get(key) or ""))!=64: reasons.append("request_"+key+"_required")
        for key in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if r.get(key) is not False: reasons.append("request_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_result(r):
        r=dict(r or {}); reasons=[]
        exp=str(r.get("result_fingerprint") or ""); m=dict(r); m.pop("result_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("result_schema_version")
        if len(exp)!=64: reasons.append("result_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("result_fingerprint_mismatch")
        required=tuple(r.get("required_test_ids") or [])
        rows=list(r.get("test_results") or [])
        ids=tuple(str(x.get("test_id") or "") for x in rows)
        if ids!=required: reasons.append("result_test_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in rows)
        passed=bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses)
        if r.get("validation_status")!=("passed" if passed else "failed"): reasons.append("result_validation_status_false_claim")
        if r.get("all_required_tests_reported") is not True: reasons.append("result_all_required_tests_reported_required")
        if r.get("distinct_recurrence_provenance_bound") is not True: reasons.append("result_distinct_recurrence_provenance_bound_required")
        if r.get("dedupe_contract")!="outcome_fingerprint": reasons.append("result_dedupe_contract_required")
        src=tuple(str(x) for x in (r.get("source_outcome_fingerprints") or []))
        if len(src)!=len(set(src)): reasons.append("result_duplicate_source_outcome_fingerprint")
        if int(r.get("distinct_outcome_count") or 0)!=len(src): reasons.append("result_distinct_outcome_count_mismatch")
        minimum=max(2,int(r.get("minimum_distinct_outcomes") or 2))
        if len(src)<minimum: reasons.append("result_insufficient_distinct_recurrence")
        for key in ("request_fingerprint","evidence_fingerprint","distinct_recurrence_provenance_fingerprint","learning_ledger_tip_hash","learned_recipe_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(r.get(key) or ""))!=64: reasons.append("result_"+key+"_required")
        for key in ("claims_staged","claims_pushed","claims_merged","claims_promoted","merge_authority","promotion_authority"):
            if r.get(key) is not False: reasons.append("result_"+key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def validate(self, request, result, *, current_baseline_commit):
        request=dict(request or {}); result=dict(result or {})
        reasons=list(self._verify_request(request))+list(self._verify_result(result))
        if str(result.get("request_fingerprint") or "")!=str(request.get("request_fingerprint") or ""): reasons.append("request_result_request_fingerprint_mismatch")
        if str(result.get("baseline_commit") or "")!=str(request.get("baseline_commit") or ""): reasons.append("request_result_baseline_mismatch")
        if str(current_baseline_commit or "")!=str(request.get("baseline_commit") or ""): reasons.append("current_baseline_commit_mismatch")
        for key,reason in (("target_branch","request_result_target_branch_mismatch"),("evidence_fingerprint","request_result_evidence_mismatch"),("distinct_recurrence_provenance_fingerprint","request_result_distinct_recurrence_provenance_mismatch"),("learning_ledger_tip_hash","request_result_learning_ledger_tip_mismatch"),("original_learned_proposal_id","request_result_original_learned_proposal_mismatch"),("learned_recipe_fingerprint","request_result_learned_recipe_mismatch"),("learned_failure_key","request_result_learned_failure_key_mismatch"),("sealed_recipe_proposal_id","request_result_sealed_recipe_proposal_mismatch"),("sealed_recipe_fingerprint","request_result_sealed_recipe_fingerprint_mismatch"),("snapshot_fingerprint","request_result_snapshot_mismatch"),("plan_fingerprint","request_result_plan_mismatch")):
            if str(result.get(key) or "")!=str(request.get(key) or ""): reasons.append(reason)
        if tuple(result.get("source_outcome_fingerprints") or [])!=tuple(request.get("source_outcome_fingerprints") or []): reasons.append("request_result_source_outcome_fingerprints_mismatch")
        if tuple(result.get("source_learning_record_hashes") or [])!=tuple(request.get("source_learning_record_hashes") or []): reasons.append("request_result_source_learning_record_hashes_mismatch")
        if int(result.get("distinct_outcome_count") or 0)!=int(request.get("distinct_outcome_count") or 0): reasons.append("request_result_distinct_outcome_count_mismatch")
        if tuple(result.get("required_test_ids") or [])!=tuple(request.get("required_test_ids") or []): reasons.append("request_result_required_test_ids_mismatch")
        if result.get("validation_status")!="passed": reasons.append("validation_not_passed")
        reasons=tuple(dict.fromkeys(reasons))
        return DistinctRecurrencePromotionReadinessDecision(not reasons,reasons,str(request.get("request_fingerprint") or "") or None,str(result.get("result_fingerprint") or "") or None,str(request.get("distinct_recurrence_provenance_fingerprint") or "") or None,str(request.get("learned_recipe_fingerprint") or "") or None,int(request.get("distinct_outcome_count") or 0),False,False)
