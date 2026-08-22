from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

class OutcomeAwareStageGateError(ValueError):
    pass

@dataclass(frozen=True)
class OutcomeAwareStageDecision:
    ready_for_trusted_staging:bool
    reasons:tuple[str,...]
    evidence_fingerprint:str|None
    outcome_preflight_provenance_fingerprint:str|None
    baseline_commit:str|None
    touched_files:tuple[str,...]
    required_tests:tuple[str,...]
    execution_authority:bool=False
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class OutcomeAwareStageGate:
    """
    Stage-readiness gate for v0.70 evidence created from factual promotion learning.

    It preserves legacy stage checks while additionally requiring the exact
    outcome-preflight provenance binding introduced in v0.70.
    """

    def __init__(self,*,trusted_test_ids=()):
        self.trusted_test_ids=frozenset(map(str,trusted_test_ids))

    @staticmethod
    def _safe_rel(v):
        p=Path(str(v))
        if p.is_absolute() or ".." in p.parts:
            raise OutcomeAwareStageGateError("stage_gate_path_escape")
        return p.as_posix()

    @staticmethod
    def verify_evidence(evidence):
        e=dict(evidence or {})
        reasons=[]
        expected=str(e.get("evidence_fingerprint") or "")
        material=dict(e)
        material.pop("evidence_fingerprint",None)

        if e.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(expected)!=64:
            reasons.append("evidence_fingerprint_missing")
        elif _sha(_c(material))!=expected:
            reasons.append("evidence_fingerprint_mismatch")

        if e.get("outcome_preflight_provenance_bound") is not True:
            reasons.append("outcome_preflight_provenance_bound_required")
        if len(str(e.get("outcome_preflight_provenance_fingerprint") or ""))!=64:
            reasons.append("outcome_preflight_provenance_fingerprint_required")

        for key in (
            "learned_recipe_fingerprint",
            "catalog_fingerprint",
            "sealed_recipe_fingerprint",
            "snapshot_fingerprint",
            "plan_fingerprint",
        ):
            if len(str(e.get(key) or ""))!=64:
                reasons.append(key+"_required")

        if not str(e.get("original_learned_proposal_id") or ""):
            reasons.append("original_learned_proposal_id_required")
        if not str(e.get("learned_failure_key") or ""):
            reasons.append("learned_failure_key_required")

        for key in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def validate(
        self,
        evidence,
        *,
        current_baseline_commit,
        current_snapshot_fingerprint,
        current_scope_paths,
    ):
        e=dict(evidence or {})
        reasons=list(self.verify_evidence(e))

        baseline=str(e.get("baseline_commit") or "")
        current=str(current_baseline_commit or "")
        if not current:
            reasons.append("current_baseline_commit_required")
        elif baseline!=current:
            reasons.append("baseline_commit_mismatch")

        snapshot=str(e.get("snapshot_fingerprint") or "")
        current_snapshot=str(current_snapshot_fingerprint or "")
        if len(current_snapshot)!=64:
            reasons.append("current_snapshot_fingerprint_required")
        elif snapshot!=current_snapshot:
            reasons.append("snapshot_fingerprint_mismatch")

        scope=set(self._safe_rel(x) for x in (current_scope_paths or []))
        touched=tuple(sorted(dict.fromkeys(
            self._safe_rel(x) for x in (e.get("touched_files") or [])
        )))
        if not touched:
            reasons.append("touched_files_required")
        for rel in touched:
            if rel not in scope:
                reasons.append("touched_file_not_in_current_scope:"+rel)

        tests=tuple(sorted(dict.fromkeys(
            str(x).strip()
            for x in (e.get("required_tests") or [])
            if str(x).strip()
        )))
        if not tests:
            reasons.append("required_tests_missing")
        for tid in tests:
            if self.trusted_test_ids and tid not in self.trusted_test_ids:
                reasons.append("untrusted_test_id:"+tid)

        reasons=tuple(dict.fromkeys(reasons))
        return OutcomeAwareStageDecision(
            ready_for_trusted_staging=not reasons,
            reasons=reasons,
            evidence_fingerprint=str(e.get("evidence_fingerprint") or "") or None,
            outcome_preflight_provenance_fingerprint=
                str(e.get("outcome_preflight_provenance_fingerprint") or "") or None,
            baseline_commit=baseline or None,
            touched_files=touched,
            required_tests=tests,
            execution_authority=False,
        )
