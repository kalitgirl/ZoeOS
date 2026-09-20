from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.evolution_journal import EvolutionJournal, EvolutionJournalError


PROPOSAL_A = "a" * 64
PROPOSAL_B = "b" * 64


def run():
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "evolution-journal.json"
        journal = EvolutionJournal(path)

        empty = journal.status()
        assert empty["verification"]["ok"] is True
        assert empty["record_count"] == 0
        assert empty["candidate_confidence"] == {}

        first = journal.append(
            candidate_id="journal_candidate",
            proposal_fingerprint=PROPOSAL_A,
            outcome="success",
            validation_passed=True,
            rollback_performed=False,
            starting_confidence=0.60,
            evidence={"validation_run": "runtime-728"},
        )
        assert first["sequence"] == 1
        assert first["previous_fingerprint"] == "0" * 64
        assert first["confidence_before"] == 0.60
        assert first["confidence_after"] == 0.65

        second = journal.append(
            candidate_id="journal_candidate",
            proposal_fingerprint=PROPOSAL_B,
            outcome="failure",
            validation_passed=False,
            rollback_performed=True,
            starting_confidence=0.99,
            evidence={"reason": "regression caught"},
        )
        assert second["sequence"] == 2
        assert second["previous_fingerprint"] == first["record_fingerprint"]
        assert second["confidence_before"] == 0.65
        assert second["confidence_after"] == 0.55

        status = journal.status()
        assert status["verification"]["ok"] is True
        assert status["record_count"] == 2
        assert status["success_count"] == 1
        assert status["failure_count"] == 1
        assert status["rollback_count"] == 1
        assert status["candidate_confidence"]["journal_candidate"] == 0.55
        assert status["next_sequence"] == 3

        same_bytes = path.read_bytes()
        reread = EvolutionJournal(path).status()
        assert reread == status
        assert path.read_bytes() == same_bytes

        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["records"][0]["outcome"] = "failure"
        path.write_text(json.dumps(raw, sort_keys=True), encoding="utf-8")
        tampered = journal.status()
        assert tampered["verification"]["ok"] is False
        assert "record_fingerprint_mismatch" in tampered["verification"]["reasons"]

        blocked = False
        try:
            journal.append(
                candidate_id="must_not_append_to_corrupt_journal",
                proposal_fingerprint="c" * 64,
                outcome="success",
                validation_passed=True,
                rollback_performed=False,
                starting_confidence=0.5,
            )
        except EvolutionJournalError as exc:
            blocked = "journal_integrity_failed" in str(exc)
        assert blocked is True

    with tempfile.TemporaryDirectory() as td:
        invalid = EvolutionJournal(Path(td) / "journal.json")
        rejected = False
        try:
            invalid.append(
                candidate_id="bad",
                proposal_fingerprint="not-a-sha",
                outcome="success",
                validation_passed=True,
                rollback_performed=False,
                starting_confidence=0.5,
            )
        except EvolutionJournalError as exc:
            rejected = "proposal_fingerprint" in str(exc)
        assert rejected is True

    print(json.dumps({
        "evolution_journal_empty_state": "pass",
        "atomic_persistent_append": "pass",
        "hash_chain_integrity": "pass",
        "success_confidence_calibration": "pass",
        "failure_confidence_calibration": "pass",
        "rollback_learning": "pass",
        "deterministic_reread": "pass",
        "tamper_detection": "pass",
        "corrupt_journal_append_blocked": "pass",
        "invalid_proposal_fingerprint_rejected": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    run()
