"""Bounded, single-read adapters for existing ZoeOS journals; no new store."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat

from zoeos_integration.verified_outcome_learning import EVIDENCE_SCHEMA, JOURNAL_SCHEMA
from .safe_evolution_proposal_engine import canonical, development_outcomes, fingerprint
from .evolution_journal import EvolutionJournal
from .ci_learning import record_outcome

MAX_JOURNAL_BYTES = 4 * 1024 * 1024
MAX_RECORDS = 4096
WINDOW = 256


class EvolutionEvidenceError(ValueError):
    pass


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvolutionEvidenceError("duplicate_json_key")
        result[key] = value
    return result


def _constant(value):
    raise EvolutionEvidenceError("nonfinite_json_value")


def _snapshot(path, schema):
    """Verify the exact bytes consumed, rather than checking then rereading a file."""
    try:
        descriptor = os.open(Path(path), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise EvolutionEvidenceError("journal_unreadable") from exc
    with os.fdopen(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise EvolutionEvidenceError("journal_must_be_regular_file")
        raw = handle.read(MAX_JOURNAL_BYTES + 1)
    if len(raw) > MAX_JOURNAL_BYTES:
        raise EvolutionEvidenceError("journal_byte_limit")
    try:
        lines = raw.decode("utf-8").splitlines()
        if len(lines) > MAX_RECORDS:
            raise EvolutionEvidenceError("journal_record_limit")
        records = []
        previous = "GENESIS"
        for sequence, line in enumerate(lines, 1):
            record = json.loads(line, object_pairs_hook=_object, parse_constant=_constant)
            if not isinstance(record, dict):
                raise EvolutionEvidenceError("journal_record_must_be_object")
            actual_schema = record.get("schema" if isinstance(schema, str) else "schema_version")
            if type(actual_schema) is not type(schema) or actual_schema != schema:
                raise EvolutionEvidenceError("journal_schema")
            if type(record.get("sequence")) is not int or record["sequence"] != sequence or record.get("previous_hash") != previous:
                raise EvolutionEvidenceError("journal_chain")
            digest = record.get("record_hash")
            material = {k: v for k, v in record.items() if k != "record_hash"}
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or fingerprint(material) != digest:
                raise EvolutionEvidenceError("journal_hash")
            previous = digest
            records.append(record)
        return records
    except (UnicodeError, ValueError, TypeError, RecursionError) as exc:
        raise EvolutionEvidenceError("journal_invalid:" + str(exc)) from exc


def _summary(records, selected, duplicates):
    return {"records_scanned": len(records), "records_used": len(selected),
            "duplicate_records_ignored": duplicates, "window_limit": WINDOW,
            "record_hashes": [row["record_hash"] for row in selected]}


def outcome_snapshot(path):
    records = _snapshot(path, JOURNAL_SCHEMA)
    unique = {}
    duplicates = 0
    for record in records:
        evidence = {key: record.get(key) for key in (
            "attempt_id", "candidate_key", "baseline_commit_sha", "outcome", "validation_status",
            "autonomy_decision", "rollback_state", "failure_reasons", "resulting_commit_sha",
        )}
        evidence.update(schema=EVIDENCE_SCHEMA, fingerprint_sha256=record.get("evidence_fingerprint_sha256"))
        checked = development_outcomes([evidence])[0]
        authority = record.get("authority")
        expected_authority = {"mode": "advisory_learning_only", "may_execute_commands": False,
                              "may_edit_files": False, "may_stage_or_push": False, "may_merge": False, "may_promote": False}
        if canonical(authority) != canonical(expected_authority):
            raise EvolutionEvidenceError("journal_authority_invalid")
        key = checked["attempt_id"]
        if key in unique:
            if unique[key][0] != checked:
                raise EvolutionEvidenceError("conflicting_development_attempt")
            duplicates += 1
            continue
        unique[key] = (checked, record)
    selected = list(unique.values())[-WINDOW:]
    return [item[0] for item in selected], _summary(records, [item[1] for item in selected], duplicates)


def evolution_snapshot(path):
    """Read the persistent Evolution Journal once; only CI-bound records become outcomes.

    Older metadata-only entries remain visible with their original confidence
    calibration. They do not invent missing revision/authorization bindings.
    """
    payload = EvolutionJournal(path).read_verified()
    outcomes = []
    hashes = []
    confidence = {}
    for record in payload["records"]:
        confidence[record["candidate_id"]] = record["confidence_after"]
        outcome = record_outcome(record)
        if outcome is not None:
            outcomes.append(outcome)
            hashes.append(record["record_fingerprint"])
    return development_outcomes(outcomes), {
        "records_scanned": len(payload["records"]), "records_used": len(outcomes),
        "metadata_only_records": len(payload["records"]) - len(outcomes),
        "record_hashes": hashes, "journal_fingerprint": payload["journal_fingerprint"],
        "candidate_confidence": confidence,
    }


def execution_snapshot(path):
    records = _snapshot(path, 1)
    unique = {}
    duplicates = 0
    ignored = 0
    for record in records:
        if record.get("skill_id") == "evolution":
            ignored += 1  # Reading a suggestion is not a successful development change.
            continue
        execution_id = record.get("execution_id")
        skill_id = record.get("skill_id")
        if not isinstance(execution_id, str) or not 1 <= len(execution_id) <= 240:
            raise EvolutionEvidenceError("execution_id_invalid")
        if not isinstance(skill_id, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", skill_id):
            raise EvolutionEvidenceError("execution_skill_id_invalid")
        status = record.get("status")
        expected = {"succeeded": (True, True, True), "failed": (True, True, False), "blocked": (False, False, False)}.get(status)
        if expected is None or any(record.get(key) is not value for key, value in zip(("preflight_ready", "started", "succeeded"), expected)):
            raise EvolutionEvidenceError("execution_status_inconsistent")
        blockers = record.get("blockers")
        if not isinstance(blockers, list) or len(blockers) > 32 or any(not isinstance(x, str) or not x or len(x) > 500 for x in blockers):
            raise EvolutionEvidenceError("execution_blockers_invalid")
        if (status == "blocked" and not blockers) or (status == "succeeded" and blockers):
            raise EvolutionEvidenceError("execution_blockers_inconsistent")
        material = {k: v for k, v in record.items() if k not in {"sequence", "previous_hash", "record_hash"}}
        if execution_id in unique:
            old = unique[execution_id]
            if material != {k: v for k, v in old.items() if k not in {"sequence", "previous_hash", "record_hash"}}:
                raise EvolutionEvidenceError("conflicting_execution_receipt")
            duplicates += 1
            continue
        unique[execution_id] = record
    selected = list(unique.values())[-WINDOW:]
    summary = _summary(records, selected, duplicates)
    summary["evolution_receipts_ignored"] = ignored
    return selected, summary
