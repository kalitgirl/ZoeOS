from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
class DistinctRecurrenceChangeEvidenceError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class DistinctRecurrenceChangeEvidence:
    @staticmethod
    def _safe_rel(value):
        p=Path(str(value))
        if p.is_absolute() or ".." in p.parts: raise DistinctRecurrenceChangeEvidenceError("evidence_path_escape")
        rel=p.as_posix()
        if not rel or rel==".": raise DistinctRecurrenceChangeEvidenceError("evidence_path_invalid")
        return rel
    @staticmethod
    def verify_provenance(p):
        p=dict(p or {}); reasons=[]; exp=str(p.get("provenance_fingerprint") or ""); m=dict(p); m.pop("provenance_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("provenance_schema_version")
        if p.get("dedupe_contract")!="outcome_fingerprint": reasons.append("provenance_dedupe_contract")
        if len(exp)!=64: reasons.append("provenance_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("provenance_fingerprint_mismatch")
        src=tuple(p.get("source_outcome_fingerprints") or [])
        if len(src)!=len(set(src)): reasons.append("duplicate_source_outcome_fingerprint")
        if len(src)<max(2,int(p.get("minimum_distinct_outcomes") or 2)): reasons.append("insufficient_distinct_factual_recurrence")
        for value in src:
            if len(str(value or ""))!=64: reasons.append("source_outcome_fingerprint_invalid")
        for k in ("learning_ledger_tip_hash","learned_recipe_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(p.get(k) or ""))!=64: reasons.append("provenance_"+k+"_required")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False: reasons.append("provenance_"+k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,p,*,baseline_commit,system_version):
        p=dict(p or {}); reasons=list(self.verify_provenance(p))
        if not str(baseline_commit or "").strip(): reasons.append("baseline_commit_required")
        if not str(system_version or "").strip(): reasons.append("system_version_required")
        touched=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (p.get("touched_files") or []))))
        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (p.get("required_tests") or []) if str(x).strip())))
        if not touched: reasons.append("touched_files_required")
        if not tests: reasons.append("required_tests_required")
        if reasons: raise DistinctRecurrenceChangeEvidenceError("|".join(dict.fromkeys(reasons)))
        e={"schema_version":1,"system_version":str(system_version),"baseline_commit":str(baseline_commit),"distinct_recurrence_provenance_bound":True,"distinct_recurrence_provenance_fingerprint":p["provenance_fingerprint"],"dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":int(p["minimum_distinct_outcomes"]),"distinct_outcome_count":int(p["distinct_outcome_count"]),"source_outcome_fingerprints":list(p["source_outcome_fingerprints"]),"source_learning_record_hashes":list(p["source_learning_record_hashes"]),"learning_ledger_tip_hash":p["learning_ledger_tip_hash"],"original_learned_proposal_id":p["original_learned_proposal_id"],"learned_recipe_fingerprint":p["learned_recipe_fingerprint"],"learned_failure_key":p["learned_failure_key"],"sealed_recipe_proposal_id":p["sealed_recipe_proposal_id"],"sealed_recipe_fingerprint":p["sealed_recipe_fingerprint"],"snapshot_fingerprint":p["snapshot_fingerprint"],"plan_fingerprint":p["plan_fingerprint"],"touched_files":list(touched),"required_tests":list(tests),"preflight_ready_to_stage":bool(p.get("preflight_ready_to_stage")),"execution_authority":False,"claims_executed":False,"claims_promoted":False}
        e["evidence_fingerprint"]=_sha(_c(e)); return e
    @staticmethod
    def verify(e):
        e=dict(e or {}); reasons=[]; exp=str(e.get("evidence_fingerprint") or ""); m=dict(e); m.pop("evidence_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("schema_version")
        if e.get("distinct_recurrence_provenance_bound") is not True: reasons.append("distinct_recurrence_provenance_bound_required")
        if len(str(e.get("distinct_recurrence_provenance_fingerprint") or ""))!=64: reasons.append("distinct_recurrence_provenance_fingerprint_required")
        if e.get("dedupe_contract")!="outcome_fingerprint": reasons.append("dedupe_contract_required")
        if len(exp)!=64: reasons.append("evidence_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("evidence_fingerprint_mismatch")
        src=tuple(e.get("source_outcome_fingerprints") or [])
        if len(src)!=len(set(src)): reasons.append("duplicate_source_outcome_fingerprint")
        if len(src)<max(2,int(e.get("minimum_distinct_outcomes") or 2)): reasons.append("insufficient_distinct_factual_recurrence")
        for k in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
