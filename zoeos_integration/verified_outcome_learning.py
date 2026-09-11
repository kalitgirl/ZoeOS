from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Mapping
import hashlib
import json
import re

EVIDENCE_SCHEMA = "zoeos.development-outcome-evidence.v1"
JOURNAL_SCHEMA = "zoeos.verified-outcome-journal.v1"
GENESIS_HASH = "GENESIS"
_SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class VerifiedOutcomeError(ValueError):
    pass


class VerifiedOutcomeJournalIntegrityError(RuntimeError):
    pass


@dataclass(frozen=True)
class JournalVerification:
    ok: bool
    record_count: int
    bad_line: int | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _hash(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _fingerprint_without_field(payload: Mapping[str, Any], field: str = "fingerprint_sha256") -> str:
    material = dict(payload)
    material.pop(field, None)
    return _hash(material)


def make_outcome_evidence(
    *,
    attempt_id: str,
    candidate_key: str,
    baseline_commit_sha: str,
    outcome: str,
    validation_status: str,
    autonomy_decision: str,
    rollback_state: str,
    failure_reasons: list[str] | None = None,
    resulting_commit_sha: str | None = None,
) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "schema": EVIDENCE_SCHEMA,
        "attempt_id": str(attempt_id),
        "candidate_key": str(candidate_key),
        "baseline_commit_sha": str(baseline_commit_sha).lower(),
        "outcome": str(outcome),
        "validation_status": str(validation_status),
        "autonomy_decision": str(autonomy_decision),
        "rollback_state": str(rollback_state),
        "failure_reasons": sorted(dict.fromkeys(str(x) for x in (failure_reasons or []) if str(x))),
        "resulting_commit_sha": str(resulting_commit_sha).lower() if resulting_commit_sha else None,
    }
    validate_outcome_evidence(evidence, require_fingerprint=False)
    evidence["fingerprint_sha256"] = _fingerprint_without_field(evidence)
    return evidence


def validate_outcome_evidence(evidence: Mapping[str, Any], *, require_fingerprint: bool = True) -> str | None:
    if evidence.get("schema") != EVIDENCE_SCHEMA:
        raise VerifiedOutcomeError("unsupported_outcome_evidence_schema")

    for field in ("attempt_id", "candidate_key"):
        value = evidence.get(field)
        if not isinstance(value, str) or not value.strip():
            raise VerifiedOutcomeError(f"invalid_{field}")

    baseline = str(evidence.get("baseline_commit_sha") or "").lower()
    if not _SHA40_RE.fullmatch(baseline):
        raise VerifiedOutcomeError("baseline_commit_sha_must_be_40_hex")

    outcome = evidence.get("outcome")
    if outcome not in {"success", "failure"}:
        raise VerifiedOutcomeError("outcome_must_be_success_or_failure")

    validation_status = evidence.get("validation_status")
    if validation_status not in {"success", "failure"}:
        raise VerifiedOutcomeError("validation_status_must_be_success_or_failure")

    autonomy_decision = evidence.get("autonomy_decision")
    if autonomy_decision not in {"allow", "reject"}:
        raise VerifiedOutcomeError("autonomy_decision_must_be_allow_or_reject")

    rollback_state = evidence.get("rollback_state")
    if rollback_state not in {"not_needed", "available", "applied", "failed"}:
        raise VerifiedOutcomeError("invalid_rollback_state")

    failure_reasons = evidence.get("failure_reasons")
    if not isinstance(failure_reasons, list) or not all(isinstance(x, str) and x for x in failure_reasons):
        raise VerifiedOutcomeError("invalid_failure_reasons")
    if failure_reasons != sorted(dict.fromkeys(failure_reasons)):
        raise VerifiedOutcomeError("failure_reasons_must_be_sorted_unique")

    resulting = evidence.get("resulting_commit_sha")
    if resulting is not None and not _SHA40_RE.fullmatch(str(resulting).lower()):
        raise VerifiedOutcomeError("resulting_commit_sha_must_be_40_hex_or_null")

    if outcome == "success":
        if validation_status != "success":
            raise VerifiedOutcomeError("successful_outcome_requires_successful_validation")
        if autonomy_decision != "allow":
            raise VerifiedOutcomeError("successful_outcome_requires_autonomy_allow")
        if failure_reasons:
            raise VerifiedOutcomeError("successful_outcome_cannot_have_failure_reasons")
        if rollback_state not in {"not_needed", "available"}:
            raise VerifiedOutcomeError("successful_outcome_has_invalid_rollback_state")
    else:
        if not failure_reasons:
            raise VerifiedOutcomeError("failed_outcome_requires_failure_reason")

    if not require_fingerprint:
        return None

    claimed = str(evidence.get("fingerprint_sha256") or "").lower()
    if not _HEX64_RE.fullmatch(claimed):
        raise VerifiedOutcomeError("outcome_evidence_fingerprint_missing_or_invalid")
    actual = _fingerprint_without_field(evidence)
    if claimed != actual:
        raise VerifiedOutcomeError("outcome_evidence_fingerprint_mismatch")
    return claimed


class VerifiedOutcomeJournal:
    """Append-only hash-chained journal for integrity-verified development outcomes.

    The journal is evidence and learning input only. It grants no command,
    repository-write, merge, or release-promotion authority.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = RLock()

    def _lines(self) -> list[str]:
        if not self.path.exists():
            return []
        return self.path.read_text(encoding="utf-8").splitlines()

    def verify_integrity(self) -> JournalVerification:
        with self._lock:
            previous = GENESIS_HASH
            count = 0
            for line_no, line in enumerate(self._lines(), start=1):
                if not line.strip():
                    return JournalVerification(False, count, line_no, "blank_line")
                try:
                    record = json.loads(line)
                except Exception:
                    return JournalVerification(False, count, line_no, "invalid_json")
                if record.get("schema") != JOURNAL_SCHEMA:
                    return JournalVerification(False, count, line_no, "schema")
                if record.get("sequence") != count + 1:
                    return JournalVerification(False, count, line_no, "sequence")
                if record.get("previous_hash") != previous:
                    return JournalVerification(False, count, line_no, "previous_hash")
                expected = record.get("record_hash")
                if not isinstance(expected, str) or not _HEX64_RE.fullmatch(expected):
                    return JournalVerification(False, count, line_no, "record_hash_missing_or_invalid")
                material = dict(record)
                material.pop("record_hash", None)
                if _hash(material) != expected:
                    return JournalVerification(False, count, line_no, "record_hash_mismatch")
                previous = expected
                count += 1
            return JournalVerification(True, count)

    def _require_integrity(self) -> JournalVerification:
        verification = self.verify_integrity()
        if not verification.ok:
            raise VerifiedOutcomeJournalIntegrityError(
                f"verified_outcome_journal_corrupt:line={verification.bad_line}:reason={verification.reason}"
            )
        return verification

    def append_verified(self, evidence: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            evidence_fp = validate_outcome_evidence(evidence, require_fingerprint=True)
            verification = self._require_integrity()
            lines = self._lines()
            previous = GENESIS_HASH if not lines else json.loads(lines[-1])["record_hash"]
            record: dict[str, Any] = {
                "schema": JOURNAL_SCHEMA,
                "sequence": verification.record_count + 1,
                "attempt_id": evidence["attempt_id"],
                "candidate_key": evidence["candidate_key"],
                "baseline_commit_sha": evidence["baseline_commit_sha"],
                "outcome": evidence["outcome"],
                "validation_status": evidence["validation_status"],
                "autonomy_decision": evidence["autonomy_decision"],
                "rollback_state": evidence["rollback_state"],
                "failure_reasons": list(evidence["failure_reasons"]),
                "resulting_commit_sha": evidence.get("resulting_commit_sha"),
                "evidence_fingerprint_sha256": evidence_fp,
                "previous_hash": previous,
                "authority": {
                    "mode": "advisory_learning_only",
                    "may_execute_commands": False,
                    "may_edit_files": False,
                    "may_stage_or_push": False,
                    "may_merge": False,
                    "may_promote": False,
                },
            }
            record["record_hash"] = _hash(record)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
            return record

    def read_verified(self) -> list[dict[str, Any]]:
        with self._lock:
            self._require_integrity()
            return [json.loads(line) for line in self._lines() if line.strip()]

    def learning_signals(self) -> list[dict[str, Any]]:
        """Return deterministic advisory ranking signals from verified records only."""
        stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"successes": 0, "failures": 0, "failure_reasons": defaultdict(int)})
        for record in self.read_verified():
            key = record["candidate_key"]
            if record["outcome"] == "success":
                stats[key]["successes"] += 1
            else:
                stats[key]["failures"] += 1
                for reason in record.get("failure_reasons") or []:
                    stats[key]["failure_reasons"][reason] += 1

        signals: list[dict[str, Any]] = []
        for key in sorted(stats):
            item = stats[key]
            successes = int(item["successes"])
            failures = int(item["failures"])
            signals.append(
                {
                    "kind": "verified_development_outcome",
                    "candidate_key": key,
                    "successes": successes,
                    "failures": failures,
                    "net_score": successes - failures,
                    "failure_reasons": [
                        {"reason": reason, "count": count}
                        for reason, count in sorted(item["failure_reasons"].items(), key=lambda pair: (-pair[1], pair[0]))
                    ],
                    "advisory_only": True,
                }
            )
        return signals
