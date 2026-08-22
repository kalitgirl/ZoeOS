from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

class DistinctRecurrenceStageGateError(ValueError):
    pass

@dataclass(frozen=True)
class DistinctRecurrenceStageDecision:
    ready_for_trusted_staging: bool
    reasons: tuple[str, ...]
    evidence_fingerprint: str | None
    distinct_recurrence_provenance_fingerprint: str | None
    baseline_commit: str | None
    source_outcome_count: int
    touched_files: tuple[str, ...]
    required_tests: tuple[str, ...]
    execution_authority: bool = False
    staging_authority: bool = False

    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class DistinctRecurrenceStageGate:
    """
    Trusted-staging readiness gate for v0.84 distinct-recurrence evidence.

    It re-verifies the evidence seal and requires the exact v0.83 provenance
    binding, unique factual source outcomes, current baseline/snapshot identity,
    current file scope, and trusted test IDs. It never stages or executes.
    """

    def __init__(self, *, trusted_test_ids=(), min_distinct_outcomes=2):
        self.trusted_test_ids = frozenset(map(str, trusted_test_ids))
        self.min_distinct_outcomes = max(2, int(min_distinct_outcomes))

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise DistinctRecurrenceStageGateError("stage_gate_path_escape")
        rel = path.as_posix()
        if not rel or rel == ".":
            raise DistinctRecurrenceStageGateError("stage_gate_path_invalid")
        return rel

    def verify_evidence(self, evidence):
        e = dict(evidence or {})
        reasons = []
        expected = str(e.get("evidence_fingerprint") or "")
        material = dict(e)
        material.pop("evidence_fingerprint", None)

        if e.get("schema_version") != 1:
            reasons.append("schema_version")
        if e.get("distinct_recurrence_provenance_bound") is not True:
            reasons.append("distinct_recurrence_provenance_bound_required")
        if len(str(e.get("distinct_recurrence_provenance_fingerprint") or "")) != 64:
            reasons.append("distinct_recurrence_provenance_fingerprint_required")
        if e.get("dedupe_contract") != "outcome_fingerprint":
            reasons.append("outcome_fingerprint_dedupe_contract_required")
        if len(expected) != 64:
            reasons.append("evidence_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("evidence_fingerprint_mismatch")

        source = tuple(str(x) for x in (e.get("source_outcome_fingerprints") or []))
        if len(source) != len(set(source)):
            reasons.append("duplicate_source_outcome_fingerprint")
        required_min = max(
            self.min_distinct_outcomes,
            int(e.get("minimum_distinct_outcomes") or 2),
        )
        if len(source) < required_min:
            reasons.append("insufficient_distinct_factual_recurrence")
        if int(e.get("distinct_outcome_count") or 0) != len(source):
            reasons.append("distinct_outcome_count_mismatch")
        for value in source:
            if len(value) != 64:
                reasons.append("source_outcome_fingerprint_invalid")

        record_hashes = tuple(e.get("source_learning_record_hashes") or [])
        if len(record_hashes) != len(source):
            reasons.append("source_learning_record_count_mismatch")
        for value in record_hashes:
            if len(str(value or "")) != 64:
                reasons.append("source_learning_record_hash_invalid")

        for key in (
            "learning_ledger_tip_hash",
            "learned_recipe_fingerprint",
            "sealed_recipe_fingerprint",
            "snapshot_fingerprint",
            "plan_fingerprint",
        ):
            if len(str(e.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if e.get("preflight_ready_to_stage") is not True:
            reasons.append("preflight_not_ready")
        for key in ("execution_authority", "claims_executed", "claims_promoted"):
            if e.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def validate(
        self,
        evidence,
        *,
        current_baseline_commit,
        current_snapshot_fingerprint,
        current_scope_paths,
    ):
        e = dict(evidence or {})
        reasons = list(self.verify_evidence(e))

        baseline = str(e.get("baseline_commit") or "")
        current_baseline = str(current_baseline_commit or "")
        if not current_baseline:
            reasons.append("current_baseline_commit_required")
        elif baseline != current_baseline:
            reasons.append("baseline_commit_mismatch")

        snapshot = str(e.get("snapshot_fingerprint") or "")
        current_snapshot = str(current_snapshot_fingerprint or "")
        if len(current_snapshot) != 64:
            reasons.append("current_snapshot_fingerprint_required")
        elif snapshot != current_snapshot:
            reasons.append("snapshot_fingerprint_mismatch")

        scope = set(self._safe_rel(x) for x in (current_scope_paths or []))
        touched = tuple(sorted(dict.fromkeys(
            self._safe_rel(x) for x in (e.get("touched_files") or [])
        )))
        if not touched:
            reasons.append("touched_files_required")
        for rel in touched:
            if rel not in scope:
                reasons.append("touched_file_not_in_current_scope:" + rel)

        tests = tuple(sorted(dict.fromkeys(
            str(x).strip()
            for x in (e.get("required_tests") or [])
            if str(x).strip()
        )))
        if not tests:
            reasons.append("required_tests_missing")
        for test_id in tests:
            if self.trusted_test_ids and test_id not in self.trusted_test_ids:
                reasons.append("untrusted_test_id:" + test_id)

        reasons = tuple(dict.fromkeys(reasons))
        return DistinctRecurrenceStageDecision(
            ready_for_trusted_staging=not reasons,
            reasons=reasons,
            evidence_fingerprint=str(e.get("evidence_fingerprint") or "") or None,
            distinct_recurrence_provenance_fingerprint=(
                str(e.get("distinct_recurrence_provenance_fingerprint") or "") or None
            ),
            baseline_commit=baseline or None,
            source_outcome_count=len(e.get("source_outcome_fingerprints") or []),
            touched_files=touched,
            required_tests=tests,
            execution_authority=False,
            staging_authority=False,
        )
