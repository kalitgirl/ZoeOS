from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

from .change_evidence_bundle import ChangeEvidenceBundle

@dataclass(frozen=True)
class StageReadinessDecision:
    ready_for_trusted_staging: bool
    reasons: tuple[str, ...]
    evidence_fingerprint: str | None
    baseline_commit: str | None
    snapshot_fingerprint: str | None
    touched_files: tuple[str, ...]
    required_tests: tuple[str, ...]
    execution_authority: bool = False

    def to_dict(self):
        return asdict(self)

class StageReadinessGate:
    """
    Verify whether a sealed v0.30 change-evidence record is still current enough
    to hand to a separate trusted staging workflow.

    This gate never stages files, runs tests, executes commands, or promotes a
    release. "ready_for_trusted_staging" means only that deterministic metadata
    checks passed.
    """

    def __init__(self, *, trusted_test_ids=()):
        self.trusted_test_ids = frozenset(str(x) for x in trusted_test_ids)

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("stage_gate_path_escape")
        return path.as_posix()

    def validate(
        self,
        evidence,
        *,
        current_baseline_commit,
        current_snapshot,
    ):
        evidence = dict(evidence or {})
        current_snapshot = dict(current_snapshot or {})
        reasons = []

        verification = ChangeEvidenceBundle.verify(evidence)
        reasons.extend("evidence:" + reason for reason in verification.reasons)

        evidence_baseline = str(evidence.get("baseline_commit") or "")
        current_baseline = str(current_baseline_commit or "")
        if not current_baseline:
            reasons.append("current_baseline_commit_required")
        elif evidence_baseline != current_baseline:
            reasons.append("baseline_commit_mismatch")

        evidence_snapshot = str(evidence.get("snapshot_fingerprint") or "")
        current_snapshot_fp = str(current_snapshot.get("fingerprint") or "")
        if not current_snapshot_fp:
            reasons.append("current_snapshot_fingerprint_required")
        elif evidence_snapshot != current_snapshot_fp:
            reasons.append("snapshot_fingerprint_mismatch")

        snapshot_scope = set(current_snapshot.get("files") or {}) | set(
            current_snapshot.get("missing") or []
        )

        touched = []
        for item in evidence.get("touched_files") or []:
            try:
                rel = self._safe_rel(item)
                touched.append(rel)
                if rel not in snapshot_scope:
                    reasons.append("touched_file_not_in_current_snapshot:" + rel)
            except ValueError:
                reasons.append("stage_gate_path_escape")

        tests = tuple(sorted(dict.fromkeys(str(x) for x in (evidence.get("required_tests") or []))))
        if not tests:
            reasons.append("required_tests_missing")
        if self.trusted_test_ids:
            for test_id in tests:
                if test_id not in self.trusted_test_ids:
                    reasons.append("untrusted_test_id:" + test_id)

        if evidence.get("preflight_ready_to_stage") is not True:
            reasons.append("preflight_ready_flag_required")

        if evidence.get("execution_authority") is not False:
            reasons.append("execution_authority_forbidden")
        if evidence.get("claims_executed") is not False:
            reasons.append("executed_claim_forbidden")
        if evidence.get("claims_promoted") is not False:
            reasons.append("promoted_claim_forbidden")

        reasons = tuple(dict.fromkeys(reasons))
        return StageReadinessDecision(
            ready_for_trusted_staging=not reasons,
            reasons=reasons,
            evidence_fingerprint=evidence.get("evidence_fingerprint"),
            baseline_commit=evidence_baseline or None,
            snapshot_fingerprint=evidence_snapshot or None,
            touched_files=tuple(sorted(dict.fromkeys(touched))),
            required_tests=tests,
            execution_authority=False,
        )
