from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from threading import RLock
import hashlib
import json

GENESIS_HASH = "GENESIS"
SCHEMA_VERSION = 1


class ExecutionLedgerIntegrityError(RuntimeError):
    pass


@dataclass(frozen=True)
class LedgerVerification:
    ok: bool
    record_count: int
    bad_line: int | None = None
    reason: str | None = None

    def to_dict(self):
        return asdict(self)


def _canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _hash_record(record_without_hash: dict) -> str:
    return hashlib.sha256(_canonical(record_without_hash)).hexdigest()


def _error_class(error):
    if not error:
        return None
    text = str(error)
    return text.split(":", 1)[0].strip() or "Error"


class ExecutionLearningLedger:
    """Append-only, hash-chained learning ledger for SkillExecutionReceipt events.

    The ledger is protected by a re-entrant process-local lock so ZoeOS's
    ThreadingHTTPServer cannot interleave sequence/hash-chain writes.
    """

    def __init__(self, path):
        self.path = Path(path)
        self._lock = RLock()

    def _raw_lines(self):
        if not self.path.exists():
            return []
        return self.path.read_text(encoding="utf-8").splitlines()

    def verify_integrity(self):
        with self._lock:
            previous = GENESIS_HASH
            count = 0
            for line_no, line in enumerate(self._raw_lines(), start=1):
                if not line.strip():
                    return LedgerVerification(False, count, line_no, "blank_line")
                try:
                    record = json.loads(line)
                except Exception:
                    return LedgerVerification(False, count, line_no, "invalid_json")
                if record.get("schema_version") != SCHEMA_VERSION:
                    return LedgerVerification(False, count, line_no, "schema_version")
                if record.get("sequence") != count + 1:
                    return LedgerVerification(False, count, line_no, "sequence")
                if record.get("previous_hash") != previous:
                    return LedgerVerification(False, count, line_no, "previous_hash")
                expected_hash = record.get("record_hash")
                if not isinstance(expected_hash, str):
                    return LedgerVerification(False, count, line_no, "record_hash_missing")
                material = dict(record)
                material.pop("record_hash", None)
                actual_hash = _hash_record(material)
                if actual_hash != expected_hash:
                    return LedgerVerification(False, count, line_no, "record_hash_mismatch")
                previous = expected_hash
                count += 1
            return LedgerVerification(True, count)

    def _require_integrity(self):
        verification = self.verify_integrity()
        if not verification.ok:
            raise ExecutionLedgerIntegrityError(
                f"execution_ledger_corrupt:line={verification.bad_line}:reason={verification.reason}"
            )
        return verification

    def read(self):
        with self._lock:
            self._require_integrity()
            return [json.loads(line) for line in self._raw_lines() if line.strip()]

    def append_receipt(self, receipt):
        with self._lock:
            if hasattr(receipt, "to_dict"):
                receipt = receipt.to_dict()
            if not isinstance(receipt, dict):
                raise TypeError("receipt_must_be_dict_or_to_dict_object")
            verification = self._require_integrity()
            existing = self._raw_lines()
            previous_hash = GENESIS_HASH if not existing else json.loads(existing[-1])["record_hash"]
            record = {
                "schema_version": SCHEMA_VERSION,
                "sequence": verification.record_count + 1,
                "execution_id": str(receipt.get("execution_id") or ""),
                "skill_id": str(receipt.get("skill_id") or ""),
                "status": str(receipt.get("status") or "unknown"),
                "preflight_ready": bool(receipt.get("preflight_ready")),
                "blockers": list(receipt.get("blockers") or []),
                "warnings": list(receipt.get("warnings") or []),
                "started": bool(receipt.get("started")),
                "succeeded": bool(receipt.get("succeeded")),
                "error_class": _error_class(receipt.get("error")),
                "created_at": receipt.get("created_at"),
                "completed_at": receipt.get("completed_at"),
                "previous_hash": previous_hash,
            }
            record["record_hash"] = _hash_record(record)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
            return record

    def __call__(self, receipt):
        return self.append_receipt(receipt)

    def summarize(self):
        with self._lock:
            records = self.read()
            by_status = Counter()
            by_skill = defaultdict(Counter)
            blockers = Counter()
            errors = Counter()
            for record in records:
                status = record["status"]
                skill_id = record["skill_id"]
                by_status[status] += 1
                by_skill[skill_id][status] += 1
                blockers.update(record.get("blockers") or [])
                if record.get("error_class"):
                    errors[record["error_class"]] += 1
            return {
                "record_count": len(records),
                "by_status": dict(sorted(by_status.items())),
                "by_skill": {skill: dict(sorted(counts.items())) for skill, counts in sorted(by_skill.items())},
                "blocker_counts": dict(sorted(blockers.items())),
                "error_class_counts": dict(sorted(errors.items())),
            }

    def learning_signals(self, min_count=2):
        with self._lock:
            summary = self.summarize()
            signals = []
            for blocker, count in sorted(summary["blocker_counts"].items(), key=lambda item: (-item[1], item[0])):
                if count >= min_count:
                    signals.append({
                        "kind": "recurring_blocker",
                        "key": blocker,
                        "count": count,
                        "advisory_only": True,
                    })
            for error_class, count in sorted(summary["error_class_counts"].items(), key=lambda item: (-item[1], item[0])):
                if count >= min_count:
                    signals.append({
                        "kind": "recurring_runtime_failure",
                        "key": error_class,
                        "count": count,
                        "advisory_only": True,
                    })
            return signals
