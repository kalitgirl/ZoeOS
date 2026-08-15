from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from .proof_bound_change_evidence import ProofBoundChangeEvidence

class ProofBoundStageReadinessGateError(ValueError):
    pass

@dataclass(frozen=True)
class ProofBoundStageReadinessDecision:
    ready_for_trusted_staging: bool
    reasons: tuple[str, ...]
    evidence_fingerprint: str | None
    proof_bound_preflight_provenance_fingerprint: str | None
    distinct_recurrence_proof_fingerprint: str | None
    distinct_recurrence_provenance_fingerprint: str | None
    learned_recipe_fingerprint: str | None
    baseline_commit: str | None
    distinct_recurrence_unique_outcome_count: int
    touched_files: tuple[str, ...]
    required_tests: tuple[str, ...]
    execution_authority: bool = False
    staging_authority: bool = False
    push_authority: bool = False
    merge_authority: bool = False
    promotion_authority: bool = False
    def to_dict(self): return asdict(self)

class ProofBoundStageReadinessGate:
    """Trusted-staging readiness gate for v0.98 proof-bound change evidence.

    This gate verifies the v0.98 evidence seal and requires the exact v0.97
    provenance fingerprint, baseline, snapshot, touched-file scope, and trusted
    test IDs to still match current project state. It only records readiness.
    It never executes, stages, pushes, merges, releases, or promotes.
    """

    def __init__(self, *, trusted_test_ids=(), minimum_unique_outcomes=2):
        self.trusted_test_ids=frozenset(map(str,trusted_test_ids))
        self.minimum_unique_outcomes=max(2,int(minimum_unique_outcomes))

    @staticmethod
    def _safe_rel(value):
        path=Path(str(value))
        if path.is_absolute() or '..' in path.parts:
            raise ProofBoundStageReadinessGateError('stage_readiness_path_escape')
        rel=path.as_posix()
        if not rel or rel=='.':
            raise ProofBoundStageReadinessGateError('stage_readiness_path_invalid')
        return rel

    def validate(self, evidence, *, current_baseline_commit, current_snapshot_fingerprint,
                 current_scope_paths, expected_preflight_provenance_fingerprint):
        e=dict(evidence or {})
        reasons=list(ProofBoundChangeEvidence.verify(e).reasons)

        expected_prov=str(expected_preflight_provenance_fingerprint or '')
        evidence_prov=str(e.get('proof_bound_preflight_provenance_fingerprint') or '')
        if len(expected_prov)!=64:
            reasons.append('expected_preflight_provenance_fingerprint_required')
        elif evidence_prov!=expected_prov:
            reasons.append('preflight_provenance_fingerprint_mismatch')

        baseline=str(e.get('baseline_commit') or '')
        current_baseline=str(current_baseline_commit or '')
        if not current_baseline:
            reasons.append('current_baseline_commit_required')
        elif baseline!=current_baseline:
            reasons.append('baseline_commit_mismatch')

        snapshot=str(e.get('snapshot_fingerprint') or '')
        current_snapshot=str(current_snapshot_fingerprint or '')
        if len(current_snapshot)!=64:
            reasons.append('current_snapshot_fingerprint_required')
        elif snapshot!=current_snapshot:
            reasons.append('snapshot_fingerprint_mismatch')

        unique_count=int(e.get('distinct_recurrence_unique_outcome_count') or 0)
        if unique_count < self.minimum_unique_outcomes:
            reasons.append('insufficient_distinct_factual_recurrence')

        scope=set(self._safe_rel(x) for x in (current_scope_paths or []))
        touched=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (e.get('touched_files') or []))))
        if not touched:
            reasons.append('touched_files_required')
        for rel in touched:
            if rel not in scope:
                reasons.append('touched_file_not_in_current_scope:'+rel)

        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (e.get('required_tests') or []) if str(x).strip())))
        if not tests:
            reasons.append('required_tests_missing')
        for test_id in tests:
            if self.trusted_test_ids and test_id not in self.trusted_test_ids:
                reasons.append('untrusted_test_id:'+test_id)

        reasons=tuple(dict.fromkeys(reasons))
        return ProofBoundStageReadinessDecision(
            ready_for_trusted_staging=not reasons,
            reasons=reasons,
            evidence_fingerprint=str(e.get('evidence_fingerprint') or '') or None,
            proof_bound_preflight_provenance_fingerprint=evidence_prov or None,
            distinct_recurrence_proof_fingerprint=str(e.get('distinct_recurrence_proof_fingerprint') or '') or None,
            distinct_recurrence_provenance_fingerprint=str(e.get('distinct_recurrence_provenance_fingerprint') or '') or None,
            learned_recipe_fingerprint=str(e.get('learned_recipe_fingerprint') or '') or None,
            baseline_commit=baseline or None,
            distinct_recurrence_unique_outcome_count=unique_count,
            touched_files=touched,
            required_tests=tests,
            execution_authority=False,
            staging_authority=False,
            push_authority=False,
            merge_authority=False,
            promotion_authority=False,
        )
