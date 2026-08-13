from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from pathlib import Path
from .learned_preflight_provenance import LearnedPreflightProvenance
class LearnedProvenanceEvidenceError(ValueError): pass
@dataclass(frozen=True)
class LearnedProvenanceEvidenceVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class LearnedProvenanceEvidence:
    @staticmethod
    def _safe_rel(value):
        p=Path(str(value))
        if p.is_absolute() or ".." in p.parts: raise LearnedProvenanceEvidenceError("evidence_path_escape")
        return p.as_posix()
    def build(self,preflight_bundle,learned_provenance,*,baseline_commit,component_version):
        bundle=dict(preflight_bundle or {}); prov=dict(learned_provenance or {}); reasons=[]
        v=LearnedPreflightProvenance.verify(prov)
        if not v.ok: reasons.append("learned_provenance_invalid:"+",".join(v.reasons))
        report=dict(bundle.get("report") or {}); plan=dict(bundle.get("plan") or {}); snapshot=dict(bundle.get("snapshot") or {})
        if report.get("ready_to_stage") is not True: reasons.append("preflight_not_ready")
        snapshot_fp=str(report.get("snapshot_fingerprint") or snapshot.get("fingerprint") or "")
        plan_fp=str(report.get("plan_fingerprint") or "")
        if snapshot_fp!=str(prov.get("snapshot_fingerprint") or ""): reasons.append("learned_provenance_snapshot_mismatch")
        if plan_fp!=str(prov.get("plan_fingerprint") or ""): reasons.append("learned_provenance_plan_mismatch")
        plan_files=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (plan.get("touched_files") or []))))
        prov_files=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (prov.get("touched_files") or []))))
        if plan_files!=prov_files: reasons.append("learned_provenance_files_mismatch")
        plan_tests=tuple(sorted(dict.fromkeys(str(x) for x in (plan.get("required_tests") or []))))
        prov_tests=tuple(sorted(dict.fromkeys(str(x) for x in (prov.get("required_tests") or []))))
        if plan_tests!=prov_tests: reasons.append("learned_provenance_tests_mismatch")
        if str(plan.get("proposal_id") or "")!=str(prov.get("sealed_recipe_proposal_id") or ""): reasons.append("learned_provenance_proposal_mismatch")
        if not str(baseline_commit or ""): reasons.append("baseline_commit_required")
        if not str(component_version or ""): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise LearnedProvenanceEvidenceError("|".join(reasons))
        evidence={
            "schema_version":1,"component_version":str(component_version),"baseline_commit":str(baseline_commit),
            "proposal_id":str(plan.get("proposal_id") or ""),"snapshot_fingerprint":snapshot_fp,"plan_fingerprint":plan_fp,
            "touched_files":list(plan_files),"required_tests":list(plan_tests),"learned_preflight_provenance_bound":True,
            "learned_preflight_provenance_fingerprint":str(prov["provenance_fingerprint"]),
            "original_learned_proposal_id":str(prov["original_learned_proposal_id"]),
            "learned_recipe_fingerprint":str(prov["learned_recipe_fingerprint"]),"learned_failure_key":str(prov["learned_failure_key"]),
            "catalog_fingerprint":str(prov["catalog_fingerprint"]),"sealed_recipe_fingerprint":str(prov["sealed_recipe_fingerprint"]),
            "execution_authority":False,"claims_executed":False,"claims_promoted":False,
        }
        evidence["evidence_fingerprint"]=_sha(_c(evidence)); return evidence
    @staticmethod
    def verify(evidence):
        e=dict(evidence or {}); reasons=[]; exp=str(e.get("evidence_fingerprint") or ""); m=dict(e); m.pop("evidence_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("schema_version")
        if len(exp)!=64: reasons.append("evidence_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("evidence_fingerprint_mismatch")
        if e.get("learned_preflight_provenance_bound") is not True: reasons.append("learned_preflight_provenance_bound_required")
        for k in ("learned_preflight_provenance_fingerprint","learned_recipe_fingerprint","catalog_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(e.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return LearnedProvenanceEvidenceVerification(not reasons,tuple(dict.fromkeys(reasons)))
