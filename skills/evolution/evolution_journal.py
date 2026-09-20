from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Any

from .runtime_store import atomic_write, read_json, write_lock


class EvolutionJournalError(ValueError):
    pass


@dataclass(frozen=True)
class JournalVerification:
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


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_json(value: Any) -> str:
    return _sha256_bytes(_canonical(value))


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CANDIDATE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_SENSITIVE_EVIDENCE_KEY = re.compile(r"(?:password|secret|token|api[_-]?key|credential)", re.I)
_ZERO_FINGERPRINT = "0" * 64


class EvolutionJournal:
    """Bounded, deterministic persistent learning journal for verified evolution outcomes.

    The journal writes only to the path supplied by its caller. It never runs commands,
    touches Git, edits ZoeOS source files, or promotes a release. Records are hash-chained
    and the complete journal is fingerprinted so tampering fails closed before another
    learning event can be appended.
    """

    SCHEMA_VERSION = 1
    RECORD_KIND = "zoeos_evolution_journal"
    MAX_RECORDS = 256
    MAX_JOURNAL_BYTES = 512 * 1024
    MAX_EVIDENCE_KEYS = 16
    MAX_EVIDENCE_STRING = 512

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)

    @staticmethod
    def _empty_payload() -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema_version": EvolutionJournal.SCHEMA_VERSION,
            "record_kind": EvolutionJournal.RECORD_KIND,
            "records": [],
        }
        payload["journal_fingerprint"] = _sha256_json(payload)
        return payload

    @staticmethod
    def _fingerprint_payload(payload_without_fingerprint: dict[str, Any]) -> str:
        return _sha256_json(payload_without_fingerprint)

    @staticmethod
    def _fingerprint_record(record_without_fingerprint: dict[str, Any]) -> str:
        return _sha256_json(record_without_fingerprint)

    @staticmethod
    def _validate_confidence(value: Any, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EvolutionJournalError(f"{field}_must_be_number")
        value = float(value)
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise EvolutionJournalError(f"{field}_must_be_0_to_1")
        return round(value, 6)

    @classmethod
    def _validate_evidence(cls, evidence: Any) -> dict[str, Any]:
        if evidence is None:
            return {}
        if not isinstance(evidence, dict):
            raise EvolutionJournalError("evidence_must_be_object")
        if len(evidence) > cls.MAX_EVIDENCE_KEYS:
            raise EvolutionJournalError("evidence_too_many_keys")
        normalized: dict[str, Any] = {}
        for raw_key, value in evidence.items():
            if not isinstance(raw_key, str) or not raw_key or len(raw_key) > 64:
                raise EvolutionJournalError("evidence_key_invalid")
            if _SENSITIVE_EVIDENCE_KEY.search(raw_key):
                raise EvolutionJournalError("sensitive_evidence_key_rejected")
            if isinstance(value, str):
                if len(value) > cls.MAX_EVIDENCE_STRING:
                    raise EvolutionJournalError("evidence_string_too_long")
            elif isinstance(value, bool) or value is None:
                pass
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                if not math.isfinite(float(value)):
                    raise EvolutionJournalError("evidence_number_nonfinite")
            else:
                raise EvolutionJournalError("evidence_value_must_be_scalar")
            normalized[raw_key] = value
        try:
            encoded = _canonical(normalized)
        except (TypeError, ValueError) as exc:
            raise EvolutionJournalError("evidence_not_canonical_json") from exc
        if len(encoded) > 8192:
            raise EvolutionJournalError("evidence_too_large")
        return normalized

    def _read_payload(self) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
        try:
            payload = read_json(self.path, self.MAX_JOURNAL_BYTES, missing=self._empty_payload())
            if not isinstance(payload, dict):
                raise ValueError("journal_root_must_be_object")
            return payload, ()
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            return None, ("journal_unreadable:" + str(exc),)

    def read_verified(self) -> dict[str, Any]:
        """Return one fully verified snapshot, including its journal fingerprint."""
        payload, reasons = self._read_payload()
        if payload is None or reasons:
            raise EvolutionJournalError("journal_integrity_failed:" + "|".join(reasons))
        try:
            verification = self._verify_payload(payload)
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise EvolutionJournalError("journal_integrity_failed:invalid_value") from exc
        if not verification.ok:
            raise EvolutionJournalError("journal_integrity_failed:" + "|".join(verification.reasons))
        return payload

    @classmethod
    def _verify_payload(cls, payload: dict[str, Any]) -> JournalVerification:
        reasons: list[str] = []
        expected_top_keys = {"schema_version", "record_kind", "records", "journal_fingerprint"}
        if set(payload) != expected_top_keys:
            reasons.append("journal_shape_invalid")
        if type(payload.get("schema_version")) is not int or payload.get("schema_version") != cls.SCHEMA_VERSION:
            reasons.append("schema_version")
        if payload.get("record_kind") != cls.RECORD_KIND:
            reasons.append("record_kind")

        records = payload.get("records")
        if not isinstance(records, list):
            records = []
            reasons.append("records_must_be_array")
        if len(records) > cls.MAX_RECORDS:
            reasons.append("journal_capacity_exceeded")

        supplied_journal_fingerprint = payload.get("journal_fingerprint")
        if not isinstance(supplied_journal_fingerprint, str) or not _SHA256_RE.fullmatch(supplied_journal_fingerprint):
            reasons.append("journal_fingerprint_invalid")
        else:
            unsigned_payload = dict(payload)
            unsigned_payload.pop("journal_fingerprint", None)
            if cls._fingerprint_payload(unsigned_payload) != supplied_journal_fingerprint:
                reasons.append("journal_fingerprint_mismatch")

        expected_previous = _ZERO_FINGERPRINT
        candidate_confidence: dict[str, float] = {}
        seen_record_fingerprints: set[str] = set()
        seen_event_identities: set[str] = set()
        seen_ci_attempts: set[tuple] = set()
        expected_record_keys = {
            "sequence",
            "candidate_id",
            "proposal_fingerprint",
            "event_identity",
            "outcome",
            "validation_passed",
            "rollback_performed",
            "confidence_before",
            "confidence_after",
            "previous_fingerprint",
            "evidence",
            "record_fingerprint",
        }

        for index, raw_record in enumerate(records, start=1):
            if not isinstance(raw_record, dict):
                reasons.append("record_must_be_object")
                continue
            record = dict(raw_record)
            if set(record) != expected_record_keys:
                reasons.append("record_shape_invalid")

            sequence = record.get("sequence")
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence != index:
                reasons.append("record_sequence_invalid")

            candidate_id = record.get("candidate_id")
            if not isinstance(candidate_id, str) or not _CANDIDATE_ID_RE.fullmatch(candidate_id):
                reasons.append("candidate_id_invalid")
                candidate_id = ""

            proposal_fingerprint = record.get("proposal_fingerprint")
            if not isinstance(proposal_fingerprint, str) or not _SHA256_RE.fullmatch(proposal_fingerprint):
                reasons.append("proposal_fingerprint_invalid")

            event_identity = record.get("event_identity")
            if not isinstance(event_identity, str) or not _SHA256_RE.fullmatch(event_identity):
                reasons.append("event_identity_invalid")

            outcome = record.get("outcome")
            if outcome not in {"success", "failure"}:
                reasons.append("outcome_invalid")

            validation_passed = record.get("validation_passed")
            rollback_performed = record.get("rollback_performed")
            if type(validation_passed) is not bool:
                reasons.append("validation_passed_must_be_boolean")
            if type(rollback_performed) is not bool:
                reasons.append("rollback_performed_must_be_boolean")
            if outcome == "success" and validation_passed is not True:
                reasons.append("success_requires_validation")

            try:
                confidence_before = cls._validate_confidence(record.get("confidence_before"), "confidence_before")
                confidence_after = cls._validate_confidence(record.get("confidence_after"), "confidence_after")
            except EvolutionJournalError as exc:
                reasons.append(str(exc))
                confidence_before = confidence_after = 0.0

            if candidate_id:
                expected_before = candidate_confidence.get(candidate_id, confidence_before)
                if confidence_before != expected_before:
                    reasons.append("confidence_chain_mismatch")
                if outcome == "success" and validation_passed is True:
                    expected_after = round(min(1.0, confidence_before + 0.05), 6)
                elif outcome == "failure":
                    expected_after = round(max(0.0, confidence_before - 0.10), 6)
                else:
                    expected_after = confidence_before
                if confidence_after != expected_after:
                    reasons.append("confidence_calibration_mismatch")
                candidate_confidence[candidate_id] = confidence_after

            try:
                evidence = cls._validate_evidence(record.get("evidence"))
            except EvolutionJournalError as exc:
                reasons.append(str(exc))
                evidence = {}

            supplied_previous = record.get("previous_fingerprint")
            if supplied_previous != expected_previous:
                reasons.append("previous_fingerprint_mismatch")

            unsigned_record = dict(record)
            supplied_record_fingerprint = unsigned_record.pop("record_fingerprint", None)
            if not isinstance(supplied_record_fingerprint, str) or not _SHA256_RE.fullmatch(supplied_record_fingerprint):
                reasons.append("record_fingerprint_invalid")
            else:
                if cls._fingerprint_record(unsigned_record) != supplied_record_fingerprint:
                    reasons.append("record_fingerprint_mismatch")
                if supplied_record_fingerprint in seen_record_fingerprints:
                    reasons.append("duplicate_record_fingerprint")
                seen_record_fingerprints.add(supplied_record_fingerprint)
                expected_previous = supplied_record_fingerprint

            if isinstance(event_identity, str) and _SHA256_RE.fullmatch(event_identity):
                if event_identity in seen_event_identities:
                    reasons.append("duplicate_event_identity")
                seen_event_identities.add(event_identity)
                if evidence.get("source") == "github_actions_v1":
                    ci_key = (evidence.get("repository"), evidence.get("run_id"), evidence.get("run_attempt"))
                    if ci_key in seen_ci_attempts:
                        reasons.append("duplicate_ci_attempt")
                    seen_ci_attempts.add(ci_key)
                identity_payload = {
                    "candidate_id": candidate_id,
                    "proposal_fingerprint": proposal_fingerprint,
                    "outcome": outcome,
                    "validation_passed": validation_passed,
                    "rollback_performed": rollback_performed,
                    "evidence": evidence,
                }
                if _sha256_json(identity_payload) != event_identity:
                    reasons.append("event_identity_mismatch")

        return JournalVerification(not reasons, tuple(dict.fromkeys(reasons)))

    def status(self) -> dict[str, Any]:
        payload, read_reasons = self._read_payload()
        if read_reasons or payload is None:
            verification = JournalVerification(False, read_reasons or ("journal_unreadable",))
            return {
                "verification": verification.to_dict(),
                "record_count": 0,
                "success_count": 0,
                "failure_count": 0,
                "rollback_count": 0,
                "candidate_confidence": {},
                "next_sequence": None,
                "journal_fingerprint": None,
                "repository_actions_allowed": False,
                "source_modification_allowed": False,
            }

        try:
            verification = self._verify_payload(payload)
        except (ValueError, TypeError, OverflowError, RecursionError):
            verification = JournalVerification(False, ("journal_invalid_value",))
        if not verification.ok:
            return {
                "verification": verification.to_dict(),
                "record_count": len(payload.get("records") or []) if isinstance(payload.get("records"), list) else 0,
                "success_count": 0,
                "failure_count": 0,
                "rollback_count": 0,
                "candidate_confidence": {},
                "next_sequence": None,
                "journal_fingerprint": payload.get("journal_fingerprint"),
                "repository_actions_allowed": False,
                "source_modification_allowed": False,
            }

        records = payload["records"]
        confidence: dict[str, float] = {}
        for record in records:
            confidence[record["candidate_id"]] = record["confidence_after"]
        return {
            "verification": verification.to_dict(),
            "record_count": len(records),
            "success_count": sum(1 for record in records if record["outcome"] == "success"),
            "failure_count": sum(1 for record in records if record["outcome"] == "failure"),
            "rollback_count": sum(1 for record in records if record["rollback_performed"] is True),
            "candidate_confidence": dict(sorted(confidence.items())),
            "next_sequence": len(records) + 1,
            "journal_fingerprint": payload["journal_fingerprint"],
            "repository_actions_allowed": False,
            "source_modification_allowed": False,
        }

    def _atomic_write(self, payload: dict[str, Any], *, expected_previous_journal_fingerprint: str) -> None:
        current = self.read_verified()
        if current["journal_fingerprint"] != expected_previous_journal_fingerprint:
            raise EvolutionJournalError("journal_changed_during_append")
        encoded = _canonical(payload) + b"\n"
        if len(encoded) > self.MAX_JOURNAL_BYTES:
            raise EvolutionJournalError("journal_too_large")
        atomic_write(self.path, encoded)

    def append(self, **kwargs) -> dict[str, Any]:
        return self.append_with_status(**kwargs)["record"]

    def append_with_status(self, **kwargs) -> dict[str, Any]:
        with write_lock(self.path):
            count = len(self.read_verified()["records"])
            record = self._append_locked(**kwargs)
            return {"record": record, "appended": record["sequence"] > count}

    def _append_locked(
        self,
        *,
        candidate_id: str,
        proposal_fingerprint: str,
        outcome: str,
        validation_passed: bool,
        rollback_performed: bool,
        starting_confidence: float,
        evidence: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        candidate_id = str(candidate_id or "").strip()
        if not _CANDIDATE_ID_RE.fullmatch(candidate_id):
            raise EvolutionJournalError("candidate_id_invalid")
        if not isinstance(proposal_fingerprint, str) or not _SHA256_RE.fullmatch(proposal_fingerprint):
            raise EvolutionJournalError("proposal_fingerprint_invalid")
        if outcome not in {"success", "failure"}:
            raise EvolutionJournalError("outcome_invalid")
        if type(validation_passed) is not bool:
            raise EvolutionJournalError("validation_passed_must_be_boolean")
        if type(rollback_performed) is not bool:
            raise EvolutionJournalError("rollback_performed_must_be_boolean")
        if outcome == "success" and validation_passed is not True:
            raise EvolutionJournalError("success_requires_validation")
        starting_confidence = self._validate_confidence(starting_confidence, "starting_confidence")
        evidence = self._validate_evidence(evidence)

        payload, read_reasons = self._read_payload()
        if read_reasons or payload is None:
            raise EvolutionJournalError("journal_integrity_failed:" + "|".join(read_reasons or ("journal_unreadable",)))
        verification = self._verify_payload(payload)
        if not verification.ok:
            raise EvolutionJournalError("journal_integrity_failed:" + "|".join(verification.reasons))

        records = list(payload["records"])
        identity_payload = {
            "candidate_id": candidate_id,
            "proposal_fingerprint": proposal_fingerprint,
            "outcome": outcome,
            "validation_passed": validation_passed,
            "rollback_performed": rollback_performed,
            "evidence": evidence,
        }
        event_identity = _sha256_json(identity_payload)
        for existing in records:
            if existing.get("event_identity") == event_identity:
                return dict(existing)
            other = existing["evidence"]
            if evidence.get("source") == other.get("source") == "github_actions_v1" and all(
                evidence.get(key) == other.get(key) for key in ("repository", "run_id", "run_attempt")
            ):
                raise EvolutionJournalError("conflicting_ci_attempt")
        if len(records) >= self.MAX_RECORDS:
            raise EvolutionJournalError("journal_capacity_exceeded")

        prior = [record for record in records if record["candidate_id"] == candidate_id]
        confidence_before = prior[-1]["confidence_after"] if prior else starting_confidence
        if outcome == "success":
            confidence_after = round(min(1.0, confidence_before + 0.05), 6)
        else:
            confidence_after = round(max(0.0, confidence_before - 0.10), 6)

        previous_fingerprint = records[-1]["record_fingerprint"] if records else _ZERO_FINGERPRINT
        record: dict[str, Any] = {
            "sequence": len(records) + 1,
            "candidate_id": candidate_id,
            "proposal_fingerprint": proposal_fingerprint,
            "event_identity": event_identity,
            "outcome": outcome,
            "validation_passed": validation_passed,
            "rollback_performed": rollback_performed,
            "confidence_before": confidence_before,
            "confidence_after": confidence_after,
            "previous_fingerprint": previous_fingerprint,
            "evidence": evidence,
        }
        record["record_fingerprint"] = self._fingerprint_record(record)
        records.append(record)

        previous_journal_fingerprint = payload["journal_fingerprint"]
        updated: dict[str, Any] = {
            "schema_version": self.SCHEMA_VERSION,
            "record_kind": self.RECORD_KIND,
            "records": records,
        }
        updated["journal_fingerprint"] = self._fingerprint_payload(updated)
        updated_verification = self._verify_payload(updated)
        if not updated_verification.ok:
            raise EvolutionJournalError("journal_update_invalid:" + "|".join(updated_verification.reasons))
        self._atomic_write(updated, expected_previous_journal_fingerprint=previous_journal_fingerprint)
        return dict(record)
