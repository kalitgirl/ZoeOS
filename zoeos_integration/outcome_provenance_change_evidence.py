from dataclasses import dataclass,asdict
import hashlib,json
from .change_evidence_bundle import ChangeEvidenceBundle
class OutcomeProvenanceEvidenceError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool; reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class OutcomeProvenanceChangeEvidence:
    def __init__(self,project_root): self.legacy=ChangeEvidenceBundle(project_root)
    @staticmethod
    def _verify_provenance(p):
        p=dict(p or {}); reasons=[]; exp=str(p.get("provenance_fingerprint") or ""); m=dict(p); m.pop("provenance_fingerprint",None)
        if len(exp)!=64: reasons.append("provenance_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("provenance_fingerprint_mismatch")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False: reasons.append("provenance_"+k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,preflight_bundle,provenance,*,baseline_commit,system_version):
        legacy=self.legacy.build(preflight_bundle,baseline_commit=baseline_commit,system_version=system_version)
        p=dict(provenance or {}); reasons=list(self._verify_provenance(p))
        if legacy["snapshot_fingerprint"]!=p.get("snapshot_fingerprint"): reasons.append("provenance_snapshot_mismatch")
        if legacy["plan_fingerprint"]!=p.get("plan_fingerprint"): reasons.append("provenance_plan_mismatch")
        if tuple(legacy["touched_files"])!=tuple(sorted(p.get("touched_files") or [])): reasons.append("provenance_touched_files_mismatch")
        if tuple(legacy["required_tests"])!=tuple(sorted(p.get("required_tests") or [])): reasons.append("provenance_required_tests_mismatch")
        if legacy["proposal_id"]!=p.get("sealed_recipe_proposal_id"): reasons.append("provenance_proposal_id_mismatch")
        for k in ("learned_recipe_fingerprint","catalog_fingerprint","sealed_recipe_fingerprint"):
            if len(str(p.get(k) or ""))!=64: reasons.append(k+"_required")
        if not str(p.get("original_learned_proposal_id") or ""): reasons.append("original_learned_proposal_id_required")
        if not str(p.get("learned_failure_key") or ""): reasons.append("learned_failure_key_required")
        if reasons: raise OutcomeProvenanceEvidenceError("|".join(dict.fromkeys(reasons)))
        e=dict(legacy); e.pop("evidence_fingerprint",None); e.update({"outcome_preflight_provenance_bound":True,"outcome_preflight_provenance_fingerprint":p["provenance_fingerprint"],"original_learned_proposal_id":p["original_learned_proposal_id"],"learned_recipe_fingerprint":p["learned_recipe_fingerprint"],"learned_failure_key":p["learned_failure_key"],"catalog_fingerprint":p["catalog_fingerprint"],"sealed_recipe_fingerprint":p["sealed_recipe_fingerprint"]}); e["evidence_fingerprint"]=_sha(_c(e)); return e
    @staticmethod
    def verify(e):
        e=dict(e or {}); reasons=[]; exp=str(e.get("evidence_fingerprint") or ""); m=dict(e); m.pop("evidence_fingerprint",None)
        if len(exp)!=64: reasons.append("evidence_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("evidence_fingerprint_mismatch")
        if e.get("outcome_preflight_provenance_bound") is not True: reasons.append("outcome_preflight_provenance_bound_required")
        if len(str(e.get("outcome_preflight_provenance_fingerprint") or ""))!=64: reasons.append("outcome_preflight_provenance_fingerprint_required")
        for k in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
