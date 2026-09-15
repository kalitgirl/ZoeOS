from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

class LearnedEvidenceStageGateError(ValueError): pass

@dataclass(frozen=True)
class LearnedEvidenceStageDecision:
    ready_for_trusted_staging:bool
    reasons:tuple[str,...]
    evidence_fingerprint:str|None
    learned_preflight_provenance_fingerprint:str|None
    baseline_commit:str|None
    touched_files:tuple[str,...]
    required_tests:tuple[str,...]
    execution_authority:bool=False
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class LearnedEvidenceStageGate:
    def __init__(self,*,trusted_test_ids=()):
        self.trusted_test_ids=frozenset(map(str,trusted_test_ids))
    @staticmethod
    def _safe_rel(v):
        p=Path(str(v))
        if p.is_absolute() or ".." in p.parts: raise LearnedEvidenceStageGateError("stage_gate_path_escape")
        return p.as_posix()
    @staticmethod
    def verify_evidence(e):
        e=dict(e or {}); reasons=[]; exp=str(e.get("evidence_fingerprint") or ""); m=dict(e); m.pop("evidence_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("schema_version")
        if len(exp)!=64: reasons.append("evidence_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("evidence_fingerprint_mismatch")
        if e.get("learned_preflight_provenance_bound") is not True: reasons.append("learned_preflight_provenance_bound_required")
        for k in ("learned_preflight_provenance_fingerprint","learned_recipe_fingerprint","catalog_fingerprint","sealed_recipe_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(e.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def validate(self,evidence,*,current_baseline_commit,current_snapshot_fingerprint,current_scope_paths):
        e=dict(evidence or {}); reasons=list(self.verify_evidence(e))
        baseline=str(e.get("baseline_commit") or ""); cur=str(current_baseline_commit or "")
        if not cur: reasons.append("current_baseline_commit_required")
        elif baseline!=cur: reasons.append("baseline_commit_mismatch")
        snap=str(e.get("snapshot_fingerprint") or ""); cs=str(current_snapshot_fingerprint or "")
        if len(cs)!=64: reasons.append("current_snapshot_fingerprint_required")
        elif snap!=cs: reasons.append("snapshot_fingerprint_mismatch")
        scope=set(self._safe_rel(x) for x in (current_scope_paths or []))
        touched=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (e.get("touched_files") or []))))
        if not touched: reasons.append("touched_files_required")
        for rel in touched:
            if rel not in scope: reasons.append("touched_file_not_in_current_scope:"+rel)
        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (e.get("required_tests") or []) if str(x).strip())))
        if not tests: reasons.append("required_tests_missing")
        for tid in tests:
            if self.trusted_test_ids and tid not in self.trusted_test_ids: reasons.append("untrusted_test_id:"+tid)
        reasons=tuple(dict.fromkeys(reasons))
        return LearnedEvidenceStageDecision(not reasons,reasons,str(e.get("evidence_fingerprint") or "") or None,str(e.get("learned_preflight_provenance_fingerprint") or "") or None,baseline or None,touched,tests,False)
