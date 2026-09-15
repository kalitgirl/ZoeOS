from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import argparse
import hashlib
import json
import stat
import sys

MEMORY_SCHEMA = "zoeos.safe-step-learning-memory.v1"
RECEIPT_SCHEMA = "zoeos.safe-step-evidence-receipt.v1"
_MAX_MEMORY_ENTRIES = 32
_MAX_RULES_PER_ENTRY = 8


class SafeStepEvidenceRecorderError(ValueError):
    """Raised when proposed build-loop evidence is malformed or unsafe."""


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _safe_relative_path(value: Any) -> PurePosixPath:
    raw = str(value or "").strip()
    if not raw:
        raise SafeStepEvidenceRecorderError("path_missing")
    if "\\" in raw:
        raise SafeStepEvidenceRecorderError("path_must_use_posix_separators")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise SafeStepEvidenceRecorderError("absolute_path_rejected")
    if raw != path.as_posix() or any(part in ("", ".", "..") for part in path.parts):
        raise SafeStepEvidenceRecorderError("noncanonical_or_traversal_path_rejected")
    return path


def _read_regular_file(root: Path, relative: PurePosixPath) -> bytes:
    current = Path(root)
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            info = current.lstat()
        except OSError as exc:
            raise SafeStepEvidenceRecorderError(
                f"referenced_file_missing:{relative.as_posix()}"
            ) from exc
        if stat.S_ISLNK(info.st_mode):
            raise SafeStepEvidenceRecorderError(f"symlink_rejected:{relative.as_posix()}")
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise SafeStepEvidenceRecorderError(
                f"path_component_not_directory:{relative.as_posix()}"
            )
        if index == len(relative.parts) - 1 and not stat.S_ISREG(info.st_mode):
            raise SafeStepEvidenceRecorderError(
                f"referenced_path_not_regular_file:{relative.as_posix()}"
            )
    try:
        return current.read_bytes()
    except OSError as exc:
        raise SafeStepEvidenceRecorderError(
            f"referenced_file_unreadable:{relative.as_posix()}"
        ) from exc


def _read_json(root: Path, relative: PurePosixPath, label: str) -> Mapping[str, Any]:
    raw = _read_regular_file(root, relative)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SafeStepEvidenceRecorderError(f"{label}_invalid_json") from exc
    if not isinstance(payload, Mapping):
        raise SafeStepEvidenceRecorderError(f"{label}_must_be_object")
    return payload


def _normalize_rules(value: Any, *, label: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > _MAX_RULES_PER_ENTRY:
        raise SafeStepEvidenceRecorderError(f"{label}_invalid")
    rules: list[str] = []
    for raw in value:
        rule = str(raw or "").strip()
        if not rule or len(rule) > 500:
            raise SafeStepEvidenceRecorderError(f"{label}_invalid")
        if rule not in rules:
            rules.append(rule)
    return rules


def _normalize_memory(memory: Mapping[str, Any]) -> dict[str, Any]:
    if memory.get("schema") != MEMORY_SCHEMA:
        raise SafeStepEvidenceRecorderError("memory_schema_mismatch")
    memory_id = str(memory.get("memory_id") or "").strip()
    if not memory_id or len(memory_id) > 160:
        raise SafeStepEvidenceRecorderError("memory_id_invalid")
    entries = memory.get("entries")
    if not isinstance(entries, list):
        raise SafeStepEvidenceRecorderError("memory_entries_must_be_array")
    if len(entries) > _MAX_MEMORY_ENTRIES:
        raise SafeStepEvidenceRecorderError("memory_entries_exceed_bound")

    normalized_entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for expected_sequence, raw in enumerate(entries, start=1):
        if not isinstance(raw, Mapping):
            raise SafeStepEvidenceRecorderError("memory_entry_must_be_object")
        sequence = raw.get("sequence")
        if sequence != expected_sequence:
            raise SafeStepEvidenceRecorderError(
                f"memory_sequence_not_contiguous:expected_{expected_sequence}:got_{sequence}"
            )
        result = str(raw.get("result") or "").strip()
        if result not in {"success", "failure"}:
            raise SafeStepEvidenceRecorderError(f"memory_result_invalid:{sequence}")
        evidence_id = str(raw.get("evidence_id") or "").strip()
        finding = str(raw.get("finding") or "").strip()
        if not evidence_id or len(evidence_id) > 160:
            raise SafeStepEvidenceRecorderError(f"memory_evidence_id_invalid:{sequence}")
        if evidence_id in seen_ids:
            raise SafeStepEvidenceRecorderError(f"memory_duplicate_evidence_id:{evidence_id}")
        seen_ids.add(evidence_id)
        if not finding or len(finding) > 1000:
            raise SafeStepEvidenceRecorderError(f"memory_finding_invalid:{sequence}")
        normalized_entries.append(
            {
                "sequence": sequence,
                "result": result,
                "evidence_id": evidence_id,
                "finding": finding,
                "learning_rules": _normalize_rules(
                    raw.get("learning_rules", []),
                    label=f"memory_learning_rules_invalid:{sequence}",
                ),
            }
        )
    return {"schema": MEMORY_SCHEMA, "memory_id": memory_id, "entries": normalized_entries}


def _normalize_evidence(evidence: Mapping[str, Any]) -> dict[str, Any]:
    if "sequence" in evidence:
        raise SafeStepEvidenceRecorderError("evidence_sequence_is_recorder_owned")
    result = str(evidence.get("result") or "").strip()
    if result not in {"success", "failure"}:
        raise SafeStepEvidenceRecorderError("evidence_result_invalid")
    evidence_id = str(evidence.get("evidence_id") or "").strip()
    finding = str(evidence.get("finding") or "").strip()
    if not evidence_id or len(evidence_id) > 160:
        raise SafeStepEvidenceRecorderError("evidence_id_invalid")
    if not finding or len(finding) > 1000:
        raise SafeStepEvidenceRecorderError("evidence_finding_invalid")
    return {
        "result": result,
        "evidence_id": evidence_id,
        "finding": finding,
        "learning_rules": _normalize_rules(
            evidence.get("learning_rules", []), label="evidence_learning_rules_invalid"
        ),
    }


def _authority() -> dict[str, bool]:
    return {
        "may_edit_files": False,
        "may_execute_commands": False,
        "may_merge": False,
        "may_promote": False,
        "may_stage_or_push": False,
        "may_persist_memory": False,
    }


def build_candidate_update(
    memory: Mapping[str, Any], evidence: Mapping[str, Any]
) -> dict[str, Any]:
    normalized_memory = _normalize_memory(memory)
    normalized_evidence = _normalize_evidence(evidence)
    entries = normalized_memory["entries"]
    if len(entries) >= _MAX_MEMORY_ENTRIES:
        raise SafeStepEvidenceRecorderError("memory_entries_at_capacity")
    if any(
        entry["evidence_id"] == normalized_evidence["evidence_id"] for entry in entries
    ):
        raise SafeStepEvidenceRecorderError(
            f"duplicate_evidence_id:{normalized_evidence['evidence_id']}"
        )

    appended = {
        "sequence": len(entries) + 1,
        **normalized_evidence,
    }
    candidate_memory = {
        "schema": MEMORY_SCHEMA,
        "memory_id": normalized_memory["memory_id"],
        "entries": [*entries, appended],
    }
    input_fingerprint = _fingerprint(normalized_memory)
    output_fingerprint = _fingerprint(candidate_memory)
    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "status": "candidate_memory_update_ready_for_review",
        "input_memory_fingerprint_sha256": input_fingerprint,
        "candidate_memory_fingerprint_sha256": output_fingerprint,
        "appended_evidence": appended,
        "candidate_memory": candidate_memory,
        "authority": _authority(),
        "learning_hook": {
            "observed_state": f"new_{normalized_evidence['result']}_evidence_validated",
            "next_safe_action": (
                "review_candidate_memory_update"
                if normalized_evidence["result"] == "success"
                else "review_failed_build_evidence_before_next_step"
            ),
            "reusable_rules": normalized_evidence["learning_rules"],
        },
    }
    receipt["fingerprint_sha256"] = _fingerprint(receipt)
    return receipt


def inspect_and_record_candidate(
    root: str | Path, memory_path: str, evidence_path: str
) -> dict[str, Any]:
    root_path = Path(root)
    memory = _read_json(root_path, _safe_relative_path(memory_path), "memory")
    evidence = _read_json(root_path, _safe_relative_path(evidence_path), "evidence")
    return build_candidate_update(memory, evidence)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Validate exactly one ZoeOS build-loop evidence record and emit a deterministic "
            "review-only candidate learning-memory update. No files are modified."
        )
    )
    parser.add_argument("--root", default=".")
    parser.add_argument("--memory", required=True)
    parser.add_argument("--evidence", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        receipt = inspect_and_record_candidate(args.root, args.memory, args.evidence)
    except SafeStepEvidenceRecorderError as exc:
        rejected = {
            "schema": RECEIPT_SCHEMA,
            "status": "rejected",
            "reason": str(exc),
            "authority": _authority(),
            "learning_hook": {
                "observed_state": "evidence_recording_rejected",
                "next_safe_action": "review_rejected_evidence",
                "reusable_rules": [
                    "Do not persist learning memory when evidence validation fails."
                ],
            },
        }
        rejected["fingerprint_sha256"] = _fingerprint(rejected)
        print(json.dumps(rejected, sort_keys=True))
        return 2
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
