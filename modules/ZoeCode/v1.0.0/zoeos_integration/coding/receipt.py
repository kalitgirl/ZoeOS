"""Privacy-minimised, hash-chained receipts for approved ZoeCode runs."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from threading import RLock
from typing import Any
from datetime import datetime, timezone
import hashlib
import json
import os

from .errors import CodingPreviewError


GENESIS = "GENESIS"


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


class CodingReceiptLedger:
    """Persist outcomes without prompts, source, diffs, test output, or raw paths."""

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)
        self._lock = RLock()

    def _lines(self) -> list[str]:
        if not self.path.exists():
            return []
        return self.path.read_text(encoding="utf-8").splitlines()

    def verify(self) -> dict[str, Any]:
        with self._lock:
            previous = GENESIS
            count = 0
            for line_number, line in enumerate(self._lines(), 1):
                try:
                    record = json.loads(line)
                except (TypeError, ValueError):
                    return {"ok": False, "record_count": count, "bad_line": line_number, "reason": "invalid_json"}
                if record.get("sequence") != count + 1 or record.get("previous_hash") != previous:
                    return {"ok": False, "record_count": count, "bad_line": line_number, "reason": "chain_mismatch"}
                expected = record.get("record_hash")
                material = dict(record)
                material.pop("record_hash", None)
                if not isinstance(expected, str) or expected != _sha(material):
                    return {"ok": False, "record_count": count, "bad_line": line_number, "reason": "record_hash_mismatch"}
                previous = expected
                count += 1
            return {"ok": True, "record_count": count}

    def append(self, result: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(result, Mapping):
            raise CodingPreviewError("coding_result_must_be_object")
        with self._lock:
            verification = self.verify()
            if not verification["ok"]:
                raise CodingPreviewError("coding_receipt_ledger_corrupt")
            lines = self._lines()
            previous = GENESIS if not lines else json.loads(lines[-1])["record_hash"]
            request_id = str(result.get("request_id") or "")
            tests = result.get("tests") if isinstance(result.get("tests"), list) else []
            paths = result.get("committed_paths") if isinstance(result.get("committed_paths"), list) else []
            record = {
                "schema_version": 1,
                "sequence": verification["record_count"] + 1,
                "request_id_sha256": hashlib.sha256(request_id.encode("utf-8")).hexdigest(),
                "status": "succeeded" if result.get("ok") is True and result.get("applied") is True else "failed",
                "applied": result.get("applied") is True,
                "workspace_mutated": result.get("workspace_mutated") is True,
                "committed_path_hashes": sorted(hashlib.sha256(str(path).encode("utf-8")).hexdigest() for path in paths),
                "tests": [{
                    "test_id": str(item.get("test_id") or ""),
                    "passed": item.get("passed") is True,
                    "timed_out": item.get("timed_out") is True,
                    "exit_code": item.get("exit_code") if isinstance(item.get("exit_code"), int) else None,
                    "duration_ms": item.get("duration_ms") if isinstance(item.get("duration_ms"), int) else None,
                } for item in tests if isinstance(item, Mapping)],
                "error_class": str(result.get("error") or "").split(":", 1)[0] or None,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "previous_hash": previous,
            }
            record["record_hash"] = _sha(record)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(descriptor, (json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            return record
