from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import re
from typing import Any

from .evolution_journal import EvolutionJournal


class EvolutionLearningSnapshotError(ValueError):
    pass


@dataclass(frozen=True)
class SnapshotVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CANDIDATE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


class EvolutionLearningSnapshot:
    """Create a deterministic, read-only handoff from verified Evolution learning.

    The snapshot is advisory evidence only. It cannot edit source, run commands, perform
    repository actions, or grant execution authority. Freshness is anchored to the exact
    verified Evolution Journal fingerprint supplied by ``EvolutionJournal.status()``.
    """

    SCHEMA_VERSION = 1
    RECORD_KIND = "zoeos_evolution_learning_snapshot"

    def __init__(self, journal: EvolutionJournal):
        if not isinstance(journal, EvolutionJournal):
            raise EvolutionLearningSnapshotError("evolution_journal_required")
        self.journal = journal

    @staticmethod
    def _normalize_confidence_map(value: Any) -> dict[str, float]:
        if not isinstance(value, dict):
            raise EvolutionLearningSnapshotError("candidate_confidence_must_be_object")
        normalized: dict[str, float] = {}
        for raw_candidate_id, raw_confidence in value.items():
            if not isinstance(raw_candidate_id, str) or not _CANDIDATE_ID_RE.fullmatch(raw_candidate_id):
                raise EvolutionLearningSnapshotError("candidate_id_invalid")
            if isinstance(raw_confidence, bool) or not isinstance(raw_confidence, (int, float)):
                raise EvolutionLearningSnapshotError("candidate_confidence_must_be_number")
            confidence = float(raw_confidence)
            if not math.isfinite(confidence) or not 0 <= confidence <= 1:
                raise EvolutionLearningSnapshotError("candidate_confidence_must_be_0_to_1")
            normalized[raw_candidate_id] = round(confidence, 6)
        return dict(sorted(normalized.items()))

    @staticmethod
    def _nonnegative_int(value: Any, field: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise EvolutionLearningSnapshotError(f"{field}_must_be_nonnegative_integer")
        return value

    @classmethod
    def _unsigned_payload_from_status(cls, status: dict[str, Any]) -> dict[str, Any]:
        verification = status.get("verification")
        if not isinstance(verification, dict) or verification.get("ok") is not True:
            reasons = verification.get("reasons") if isinstance(verification, dict) else None
            suffix = "|".join(str(item) for item in (reasons or []))
            detail = f":{suffix}" if suffix else ""
            raise EvolutionLearningSnapshotError(f"journal_verification_failed{detail}")

        journal_fingerprint = status.get("journal_fingerprint")
        if not isinstance(journal_fingerprint, str) or not _SHA256_RE.fullmatch(journal_fingerprint):
            raise EvolutionLearningSnapshotError("journal_fingerprint_invalid")

        record_count = cls._nonnegative_int(status.get("record_count"), "record_count")
        success_count = cls._nonnegative_int(status.get("success_count"), "success_count")
        failure_count = cls._nonnegative_int(status.get("failure_count"), "failure_count")
        rollback_count = cls._nonnegative_int(status.get("rollback_count"), "rollback_count")
        if success_count + failure_count != record_count:
            raise EvolutionLearningSnapshotError("journal_outcome_counts_invalid")
        if rollback_count > record_count:
            raise EvolutionLearningSnapshotError("journal_rollback_count_invalid")

        return {
            "schema_version": cls.SCHEMA_VERSION,
            "record_kind": cls.RECORD_KIND,
            "journal_schema_version": EvolutionJournal.SCHEMA_VERSION,
            "journal_fingerprint": journal_fingerprint,
            "record_count": record_count,
            "success_count": success_count,
            "failure_count": failure_count,
            "rollback_count": rollback_count,
            "candidate_confidence": cls._normalize_confidence_map(status.get("candidate_confidence")),
            "advisory_only": True,
            "repository_actions_allowed": False,
            "source_modification_allowed": False,
            "execution_authority_granted": False,
        }

    def capture(self) -> dict[str, Any]:
        unsigned = self._unsigned_payload_from_status(self.journal.status())
        snapshot = dict(unsigned)
        snapshot["snapshot_fingerprint"] = _sha256_json(unsigned)
        return snapshot

    @classmethod
    def verify(
        cls,
        snapshot: Any,
        *,
        expected_journal_fingerprint: str | None = None,
    ) -> SnapshotVerification:
        reasons: list[str] = []
        if not isinstance(snapshot, dict):
            return SnapshotVerification(False, ("snapshot_must_be_object",))
        payload = dict(snapshot)
        expected_keys = {
            "schema_version",
            "record_kind",
            "journal_schema_version",
            "journal_fingerprint",
            "record_count",
            "success_count",
            "failure_count",
            "rollback_count",
            "candidate_confidence",
            "advisory_only",
            "repository_actions_allowed",
            "source_modification_allowed",
            "execution_authority_granted",
            "snapshot_fingerprint",
        }
        if set(payload) != expected_keys:
            reasons.append("snapshot_shape_invalid")
        if payload.get("schema_version") != cls.SCHEMA_VERSION:
            reasons.append("schema_version")
        if payload.get("record_kind") != cls.RECORD_KIND:
            reasons.append("record_kind")
        if payload.get("journal_schema_version") != EvolutionJournal.SCHEMA_VERSION:
            reasons.append("journal_schema_version")

        journal_fingerprint = payload.get("journal_fingerprint")
        if not isinstance(journal_fingerprint, str) or not _SHA256_RE.fullmatch(journal_fingerprint):
            reasons.append("journal_fingerprint_invalid")
        elif expected_journal_fingerprint is not None:
            if not isinstance(expected_journal_fingerprint, str) or not _SHA256_RE.fullmatch(expected_journal_fingerprint):
                reasons.append("expected_journal_fingerprint_invalid")
            elif journal_fingerprint != expected_journal_fingerprint:
                reasons.append("journal_fingerprint_stale")

        try:
            record_count = cls._nonnegative_int(payload.get("record_count"), "record_count")
            success_count = cls._nonnegative_int(payload.get("success_count"), "success_count")
            failure_count = cls._nonnegative_int(payload.get("failure_count"), "failure_count")
            rollback_count = cls._nonnegative_int(payload.get("rollback_count"), "rollback_count")
            if success_count + failure_count != record_count:
                reasons.append("outcome_counts_invalid")
            if rollback_count > record_count:
                reasons.append("rollback_count_invalid")
        except EvolutionLearningSnapshotError as exc:
            reasons.append(str(exc))

        try:
            cls._normalize_confidence_map(payload.get("candidate_confidence"))
        except EvolutionLearningSnapshotError as exc:
            reasons.append(str(exc))

        if payload.get("advisory_only") is not True:
            reasons.append("advisory_only_required")
        for field in (
            "repository_actions_allowed",
            "source_modification_allowed",
            "execution_authority_granted",
        ):
            if payload.get(field) is not False:
                reasons.append(f"{field}_must_be_false")

        supplied_fingerprint = payload.get("snapshot_fingerprint")
        if not isinstance(supplied_fingerprint, str) or not _SHA256_RE.fullmatch(supplied_fingerprint):
            reasons.append("snapshot_fingerprint_invalid")
        else:
            unsigned = dict(payload)
            unsigned.pop("snapshot_fingerprint", None)
            try:
                expected_fingerprint = _sha256_json(unsigned)
            except (TypeError, ValueError):
                reasons.append("snapshot_not_canonical_json")
            else:
                if expected_fingerprint != supplied_fingerprint:
                    reasons.append("snapshot_fingerprint_mismatch")

        return SnapshotVerification(not reasons, tuple(dict.fromkeys(reasons)))

    def verify_current(self, snapshot: Any) -> SnapshotVerification:
        status = self.journal.status()
        verification = status.get("verification")
        if not isinstance(verification, dict) or verification.get("ok") is not True:
            journal_reasons = verification.get("reasons") if isinstance(verification, dict) else []
            reasons = ["journal_verification_failed", *(str(item) for item in (journal_reasons or []))]
            return SnapshotVerification(False, tuple(dict.fromkeys(reasons)))

        current_fingerprint = status.get("journal_fingerprint")
        base = self.verify(snapshot, expected_journal_fingerprint=current_fingerprint)
        reasons = list(base.reasons)
        if isinstance(snapshot, dict):
            summary_fields = (
                "record_count",
                "success_count",
                "failure_count",
                "rollback_count",
                "candidate_confidence",
            )
            current_summary = {
                "record_count": status.get("record_count"),
                "success_count": status.get("success_count"),
                "failure_count": status.get("failure_count"),
                "rollback_count": status.get("rollback_count"),
                "candidate_confidence": dict(sorted((status.get("candidate_confidence") or {}).items())),
            }
            if any(snapshot.get(field) != current_summary[field] for field in summary_fields):
                reasons.append("journal_summary_mismatch")
        return SnapshotVerification(not reasons, tuple(dict.fromkeys(reasons)))
