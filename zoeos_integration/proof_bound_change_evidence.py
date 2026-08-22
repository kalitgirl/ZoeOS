from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json
from .proof_bound_preflight_provenance import ProofBoundPreflightProvenance
class ProofBoundChangeEvidenceError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _canonical(value): return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _sha256(value): return hashlib.sha256(value).hexdigest()
class ProofBoundChangeEvidence:
    @staticmethod
    def _safe_rel(value):
        path=Path(str(value))
        if path.is_absolute() or ".." in path.parts: raise ProofBoundChangeEvidenceError("evidence_path_escape")
        rel=path.as_posix()
        if not rel or rel==".": raise ProofBoundChangeEvidenceError("evidence_path_invalid")
        return rel
    @staticmethod
    def verify_provenance(provenance): return tuple(ProofBoundPreflightProvenance.verify(provenance).reasons)
    def build(self,provenance,*,baseline_commit,system_version):
        p=dict(provenance or {}); reasons=list(self.verify_provenance(p)); baseline=str(baseline_commit or "").strip(); version=str(system_version or "").strip()
        if not baseline: reasons.append("baseline_commit_required")
        if not version: reasons.append("system_version_required")
        if p.get("preflight_ready_to_stage") is not True: reasons.append("preflight_ready_to_stage_required")
        touched=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (p.get("touched_files") or []))))
        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (p.get("required_tests") or []) if str(x).strip())))
        if not touched: reasons.append("touched_files_required")
        if not tests: reasons.append("required_tests_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ProofBoundChangeEvidenceError("|".join(reasons))
        e={"schema_version":1,"system_version":version,"baseline_commit":baseline,"proof_bound_preflight_provenance_bound":True,"proof_bound_preflight_provenance_fingerprint":p["provenance_fingerprint"],"distinct_recurrence_proof_fingerprint":p["distinct_recurrence_proof_fingerprint"],"distinct_recurrence_provenance_fingerprint":p["distinct_recurrence_provenance_fingerprint"],"distinct_recurrence_unique_outcome_count":int(p["distinct_recurrence_unique_outcome_count"]),"learned_recipe_fingerprint":p["learned_recipe_fingerprint"],"sealed_recipe_proposal_id":p["sealed_recipe_proposal_id"],"sealed_recipe_fingerprint":p["sealed_recipe_fingerprint"],"catalog_fingerprint":p["catalog_fingerprint"],"snapshot_fingerprint":p["snapshot_fingerprint"],"plan_fingerprint":p["plan_fingerprint"],"touched_files":list(touched),"required_tests":list(tests),"preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False}
        e["evidence_fingerprint"]=_sha256(_canonical(e)); return e
    @staticmethod
    def verify(evidence):
        e=dict(evidence or {}); reasons=[]; expected=str(e.get("evidence_fingerprint") or ""); material=dict(e); material.pop("evidence_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("schema_version")
        if e.get("proof_bound_preflight_provenance_bound") is not True: reasons.append("proof_bound_preflight_provenance_bound_required")
        if len(str(e.get("proof_bound_preflight_provenance_fingerprint") or ""))!=64: reasons.append("proof_bound_preflight_provenance_fingerprint_required")
        for key in ("distinct_recurrence_proof_fingerprint","distinct_recurrence_provenance_fingerprint","learned_recipe_fingerprint","sealed_recipe_fingerprint","catalog_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(e.get(key) or ""))!=64: reasons.append(key+"_required")
        if int(e.get("distinct_recurrence_unique_outcome_count") or 0)<2: reasons.append("minimum_distinct_recurrence_required")
        if e.get("preflight_ready_to_stage") is not True: reasons.append("preflight_ready_to_stage_required")
        if not tuple(e.get("touched_files") or []): reasons.append("touched_files_required")
        if not tuple(e.get("required_tests") or []): reasons.append("required_tests_required")
        if len(expected)!=64: reasons.append("evidence_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected: reasons.append("evidence_fingerprint_mismatch")
        for key in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
