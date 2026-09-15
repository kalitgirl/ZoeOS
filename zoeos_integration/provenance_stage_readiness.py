from __future__ import annotations
from dataclasses import dataclass,asdict
from .stage_readiness_gate import StageReadinessGate
from .recipe_provenance import SealedRecipePreflightProvenance

@dataclass(frozen=True)
class ProvenanceStageReadinessDecision:
    ready_for_trusted_staging:bool
    reasons:tuple[str,...]
    base_gate:dict
    recipe_provenance_checked:bool
    recipe_provenance_fingerprint:str|None
    catalog_fingerprint:str|None
    recipe_fingerprint:str|None
    execution_authority:bool=False
    def to_dict(self): return asdict(self)

class ProvenanceAwareStageReadinessGate:
    def __init__(self,*,trusted_test_ids=()):
        self.base_gate=StageReadinessGate(trusted_test_ids=trusted_test_ids)
    def validate(self,evidence,*,current_baseline_commit,current_snapshot,current_recipe_provenance=None):
        evidence=dict(evidence or {})
        base=self.base_gate.validate(evidence,current_baseline_commit=current_baseline_commit,current_snapshot=current_snapshot)
        reasons=list(base.reasons); checked=False; provenance_fp=None; catalog_fp=None; recipe_fp=None
        if evidence.get("recipe_provenance_bound") is True:
            checked=True; record=dict(current_recipe_provenance or {})
            verification=SealedRecipePreflightProvenance.verify(record)
            reasons.extend("recipe_provenance:"+x for x in verification.reasons)
            provenance_fp=str(record.get("provenance_fingerprint") or ""); catalog_fp=str(record.get("catalog_fingerprint") or ""); recipe_fp=str(record.get("recipe_fingerprint") or "")
            if provenance_fp!=str(evidence.get("recipe_provenance_fingerprint") or ""): reasons.append("recipe_provenance_fingerprint_mismatch")
            if catalog_fp!=str(evidence.get("recipe_catalog_fingerprint") or ""): reasons.append("recipe_catalog_fingerprint_mismatch")
            if recipe_fp!=str(evidence.get("recipe_fingerprint") or ""): reasons.append("recipe_fingerprint_mismatch")
            if str(record.get("baseline_commit") or "")!=str(evidence.get("baseline_commit") or ""): reasons.append("recipe_provenance_baseline_mismatch")
            if str(record.get("proposal_id") or "")!=str(evidence.get("proposal_id") or ""): reasons.append("recipe_provenance_proposal_mismatch")
            if str(record.get("snapshot_fingerprint") or "")!=str(evidence.get("snapshot_fingerprint") or ""): reasons.append("recipe_provenance_snapshot_mismatch")
            if str(record.get("plan_fingerprint") or "")!=str(evidence.get("plan_fingerprint") or ""): reasons.append("recipe_provenance_plan_mismatch")
            rf=tuple(sorted(dict.fromkeys(map(str,record.get("touched_files") or [])))); ef=tuple(sorted(dict.fromkeys(map(str,evidence.get("touched_files") or []))))
            if rf!=ef: reasons.append("recipe_provenance_files_mismatch")
            rt=tuple(sorted(dict.fromkeys(map(str,record.get("required_tests") or [])))); et=tuple(sorted(dict.fromkeys(map(str,evidence.get("required_tests") or []))))
            if rt!=et: reasons.append("recipe_provenance_tests_mismatch")
        elif current_recipe_provenance is not None:
            reasons.append("unexpected_recipe_provenance_for_unbound_evidence")
        reasons=tuple(dict.fromkeys(reasons))
        return ProvenanceStageReadinessDecision(not reasons,reasons,base.to_dict(),checked,provenance_fp or None,catalog_fp or None,recipe_fp or None,False)
