from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

class DistinctRecurrenceStagingRequestError(ValueError): pass

@dataclass(frozen=True)
class DistinctRecurrenceStagingRequestVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _sha(v): return hashlib.sha256(v).hexdigest()

class DistinctRecurrenceTrustedStagingRequest:
    """Build a sealed non-executable staging request from a passing v0.85 decision.

    The request preserves the exact v0.84 evidence seal and v0.83 distinct-
    recurrence provenance identity. It does not stage, execute, push, merge,
    release, or promote anything.
    """

    @staticmethod
    def _safe_rel(value):
        p=Path(str(value))
        if p.is_absolute() or ".." in p.parts:
            raise DistinctRecurrenceStagingRequestError("staging_request_path_escape")
        rel=p.as_posix()
        if not rel or rel==".":
            raise DistinctRecurrenceStagingRequestError("staging_request_path_invalid")
        return rel

    @staticmethod
    def _verify_evidence(evidence):
        e=dict(evidence or {}); reasons=[]
        exp=str(e.get("evidence_fingerprint") or "")
        m=dict(e); m.pop("evidence_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("evidence_schema_version")
        if e.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append("distinct_recurrence_provenance_bound_required")
        if e.get("dedupe_contract")!="outcome_fingerprint":
            reasons.append("outcome_fingerprint_dedupe_contract_required")
        if len(exp)!=64: reasons.append("evidence_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("evidence_fingerprint_mismatch")
        src=tuple(str(x) for x in (e.get("source_outcome_fingerprints") or []))
        if len(src)!=len(set(src)): reasons.append("duplicate_source_outcome_fingerprint")
        minimum=max(2,int(e.get("minimum_distinct_outcomes") or 2))
        if len(src)<minimum: reasons.append("insufficient_distinct_factual_recurrence")
        if int(e.get("distinct_outcome_count") or 0)!=len(src): reasons.append("distinct_outcome_count_mismatch")
        for key in ("distinct_recurrence_provenance_fingerprint","learning_ledger_tip_hash","learned_recipe_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(e.get(key) or ""))!=64: reasons.append(key+"_required")
        if e.get("preflight_ready_to_stage") is not True: reasons.append("preflight_not_ready")
        for key in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(key) is not False: reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self,decision,evidence,*,target_branch,component_version):
        d=dict(decision.to_dict() if hasattr(decision,"to_dict") else decision or {})
        e=dict(evidence or {})
        reasons=list(self._verify_evidence(e))
        if d.get("ready_for_trusted_staging") is not True: reasons.append("stage_decision_not_ready")
        if d.get("reasons"): reasons.append("stage_decision_has_reasons")
        if d.get("execution_authority") is not False: reasons.append("stage_decision_execution_authority_must_be_false")
        if d.get("staging_authority") is not False: reasons.append("stage_decision_staging_authority_must_be_false")
        if str(d.get("evidence_fingerprint") or "")!=str(e.get("evidence_fingerprint") or ""):
            reasons.append("decision_evidence_fingerprint_mismatch")
        if str(d.get("distinct_recurrence_provenance_fingerprint") or "")!=str(e.get("distinct_recurrence_provenance_fingerprint") or ""):
            reasons.append("decision_provenance_fingerprint_mismatch")
        if str(d.get("baseline_commit") or "")!=str(e.get("baseline_commit") or ""):
            reasons.append("decision_baseline_mismatch")
        touched=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (e.get("touched_files") or []))))
        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (e.get("required_tests") or []) if str(x).strip())))
        if tuple(d.get("touched_files") or ())!=touched: reasons.append("decision_touched_files_mismatch")
        if tuple(d.get("required_tests") or ())!=tests: reasons.append("decision_required_tests_mismatch")
        if int(d.get("source_outcome_count") or 0)!=len(e.get("source_outcome_fingerprints") or []):
            reasons.append("decision_source_outcome_count_mismatch")
        if not str(target_branch or "").strip(): reasons.append("target_branch_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise DistinctRecurrenceStagingRequestError("|".join(reasons))
        request={
            "schema_version":1,"component_version":str(component_version),
            "baseline_commit":e["baseline_commit"],"target_branch":str(target_branch),
            "evidence_fingerprint":e["evidence_fingerprint"],
            "distinct_recurrence_provenance_bound":True,
            "distinct_recurrence_provenance_fingerprint":e["distinct_recurrence_provenance_fingerprint"],
            "dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":int(e["minimum_distinct_outcomes"]),
            "distinct_outcome_count":int(e["distinct_outcome_count"]),
            "source_outcome_fingerprints":list(e["source_outcome_fingerprints"]),
            "source_learning_record_hashes":list(e["source_learning_record_hashes"]),
            "learning_ledger_tip_hash":e["learning_ledger_tip_hash"],
            "original_learned_proposal_id":e["original_learned_proposal_id"],
            "learned_recipe_fingerprint":e["learned_recipe_fingerprint"],
            "learned_failure_key":e["learned_failure_key"],
            "sealed_recipe_proposal_id":e["sealed_recipe_proposal_id"],
            "sealed_recipe_fingerprint":e["sealed_recipe_fingerprint"],
            "snapshot_fingerprint":e["snapshot_fingerprint"],"plan_fingerprint":e["plan_fingerprint"],
            "touched_files":list(touched),"required_test_ids":list(tests),
            "distinct_recurrence_stage_readiness_checked":True,
            "execution_authority":False,"staging_authority":False,"push_authority":False,
            "merge_authority":False,"promotion_authority":False,
            "claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,
        }
        request["request_fingerprint"]=_sha(_c(request))
        return request

    @staticmethod
    def verify(request):
        r=dict(request or {}); reasons=[]
        exp=str(r.get("request_fingerprint") or ""); m=dict(r); m.pop("request_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(exp)!=64: reasons.append("request_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("request_fingerprint_mismatch")
        if r.get("distinct_recurrence_provenance_bound") is not True: reasons.append("distinct_recurrence_provenance_bound_required")
        if r.get("distinct_recurrence_stage_readiness_checked") is not True: reasons.append("distinct_recurrence_stage_readiness_checked_required")
        if r.get("dedupe_contract")!="outcome_fingerprint": reasons.append("dedupe_contract_required")
        src=tuple(r.get("source_outcome_fingerprints") or [])
        if len(src)!=len(set(src)): reasons.append("duplicate_source_outcome_fingerprint")
        if int(r.get("distinct_outcome_count") or 0)!=len(src): reasons.append("distinct_outcome_count_mismatch")
        for key in ("evidence_fingerprint","distinct_recurrence_provenance_fingerprint","learning_ledger_tip_hash","learned_recipe_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(r.get(key) or ""))!=64: reasons.append(key+"_required")
        for key in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return DistinctRecurrenceStagingRequestVerification(not reasons,tuple(dict.fromkeys(reasons)))
