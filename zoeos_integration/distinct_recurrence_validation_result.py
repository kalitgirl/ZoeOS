from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class DistinctRecurrenceValidationResultError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self):
        return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class DistinctRecurrenceValidationResultRecorder:
    """
    Record factual trusted validation observations for an exact v0.86
    distinct-recurrence staging request. This recorder never executes tests.
    """

    @staticmethod
    def verify_request(request):
        r=dict(request or {})
        reasons=[]
        exp=str(r.get("request_fingerprint") or "")
        m=dict(r); m.pop("request_fingerprint",None)
        if r.get("schema_version")!=1:
            reasons.append("request_schema_version")
        if len(exp)!=64:
            reasons.append("request_fingerprint_missing")
        elif _sha(_c(m))!=exp:
            reasons.append("request_fingerprint_mismatch")
        if r.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append("distinct_recurrence_provenance_bound_required")
        if r.get("distinct_recurrence_stage_readiness_checked") is not True:
            reasons.append("distinct_recurrence_stage_readiness_checked_required")
        if r.get("dedupe_contract")!="outcome_fingerprint":
            reasons.append("dedupe_contract_required")
        src=tuple(str(x) for x in (r.get("source_outcome_fingerprints") or []))
        if len(src)!=len(set(src)):
            reasons.append("duplicate_source_outcome_fingerprint")
        if int(r.get("distinct_outcome_count") or 0)!=len(src):
            reasons.append("distinct_outcome_count_mismatch")
        for key in (
            "evidence_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learning_ledger_tip_hash",
            "learned_recipe_fingerprint",
            "sealed_recipe_fingerprint",
            "snapshot_fingerprint",
            "plan_fingerprint",
        ):
            if len(str(r.get(key) or ""))!=64:
                reasons.append(key+"_required")
        for key in (
            "execution_authority","staging_authority","push_authority",
            "merge_authority","promotion_authority","claims_staged",
            "claims_pushed","claims_merged","claims_promoted"
        ):
            if r.get(key) is not False:
                reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self,request,*,runner_id,test_results,component_version):
        r=dict(request or {})
        reasons=list(self.verify_request(r))
        if not str(runner_id or "").strip():
            reasons.append("runner_id_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        required=tuple(str(x) for x in (r.get("required_test_ids") or []))
        if not required:
            reasons.append("required_test_ids_missing")

        supplied={}
        for raw in test_results or []:
            item=dict(raw or {})
            tid=str(item.get("test_id") or "").strip()
            status=str(item.get("status") or "").strip()
            if not tid:
                reasons.append("test_id_required")
                continue
            if tid in supplied:
                reasons.append("duplicate_test_result:"+tid)
                continue
            if tid not in required:
                reasons.append("undeclared_test_result:"+tid)
            if status not in {"passed","failed","not_run"}:
                reasons.append("invalid_test_status:"+tid)
            supplied[tid]={"test_id":tid,"status":status}

        for tid in required:
            if tid not in supplied:
                reasons.append("missing_test_result:"+tid)

        if reasons:
            raise DistinctRecurrenceValidationResultError(
                "|".join(dict.fromkeys(reasons))
            )

        ordered=[supplied[tid] for tid in required]
        passed=bool(required) and all(x["status"]=="passed" for x in ordered)

        result={
            "schema_version":1,
            "component_version":str(component_version),
            "request_fingerprint":r["request_fingerprint"],
            "baseline_commit":r["baseline_commit"],
            "target_branch":r["target_branch"],
            "evidence_fingerprint":r["evidence_fingerprint"],
            "distinct_recurrence_provenance_bound":True,
            "distinct_recurrence_provenance_fingerprint":
                r["distinct_recurrence_provenance_fingerprint"],
            "dedupe_contract":"outcome_fingerprint",
            "minimum_distinct_outcomes":int(r["minimum_distinct_outcomes"]),
            "distinct_outcome_count":int(r["distinct_outcome_count"]),
            "source_outcome_fingerprints":list(r["source_outcome_fingerprints"]),
            "source_learning_record_hashes":list(r["source_learning_record_hashes"]),
            "learning_ledger_tip_hash":r["learning_ledger_tip_hash"],
            "original_learned_proposal_id":r["original_learned_proposal_id"],
            "learned_recipe_fingerprint":r["learned_recipe_fingerprint"],
            "learned_failure_key":r["learned_failure_key"],
            "sealed_recipe_proposal_id":r["sealed_recipe_proposal_id"],
            "sealed_recipe_fingerprint":r["sealed_recipe_fingerprint"],
            "snapshot_fingerprint":r["snapshot_fingerprint"],
            "plan_fingerprint":r["plan_fingerprint"],
            "runner_id":str(runner_id),
            "required_test_ids":list(required),
            "test_results":ordered,
            "validation_status":"passed" if passed else "failed",
            "all_required_tests_reported":True,
            "claims_staged":False,
            "claims_pushed":False,
            "claims_merged":False,
            "claims_promoted":False,
            "merge_authority":False,
            "promotion_authority":False,
        }
        result["result_fingerprint"]=_sha(_c(result))
        return result

    @staticmethod
    def verify(result):
        r=dict(result or {})
        reasons=[]
        exp=str(r.get("result_fingerprint") or "")
        m=dict(r); m.pop("result_fingerprint",None)
        if len(exp)!=64:
            reasons.append("result_fingerprint_missing")
        elif _sha(_c(m))!=exp:
            reasons.append("result_fingerprint_mismatch")

        required=tuple(r.get("required_test_ids") or [])
        results=list(r.get("test_results") or [])
        ids=tuple(str(x.get("test_id") or "") for x in results)
        if ids!=required:
            reasons.append("test_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in results)
        passed=bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses)
        if r.get("validation_status")!=("passed" if passed else "failed"):
            reasons.append("validation_status_false_claim")
        if r.get("all_required_tests_reported") is not True:
            reasons.append("all_required_tests_reported_required")

        src=tuple(r.get("source_outcome_fingerprints") or [])
        if len(src)!=len(set(src)):
            reasons.append("duplicate_source_outcome_fingerprint")
        if int(r.get("distinct_outcome_count") or 0)!=len(src):
            reasons.append("distinct_outcome_count_mismatch")

        for key in (
            "request_fingerprint","evidence_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learning_ledger_tip_hash","learned_recipe_fingerprint",
            "sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"
        ):
            if len(str(r.get(key) or ""))!=64:
                reasons.append(key+"_required")

        for key in (
            "claims_staged","claims_pushed","claims_merged","claims_promoted",
            "merge_authority","promotion_authority"
        ):
            if r.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
