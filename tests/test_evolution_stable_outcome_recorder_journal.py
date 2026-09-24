from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.stable_outcome_recorder import StableOutcomeRecorder
from tests.test_evolution_stable_outcome_recorder import (
    FakeCoordinator,
    FakeOrchestrator,
    make_fixture,
)


class StableOutcomeRecorderJournalTests(unittest.TestCase):
    def test_real_journal_append_is_verified_and_idempotent(self):
        handoff, request, evidence, attest = make_fixture()
        with tempfile.TemporaryDirectory() as td:
            journal = EvolutionJournal(Path(td) / "evolution-journal.json")
            recorder = StableOutcomeRecorder(
                Path.cwd(),
                journal,
                orchestrator=FakeOrchestrator(True),
                validation_coordinator=FakeCoordinator(request),
            )
            first = recorder.record(
                handoff, evidence, attest, rollback_performed=False
            )
            second = recorder.record(
                handoff, evidence, attest, rollback_performed=False
            )
            status = journal.status()
            self.assertTrue(status["verification"]["ok"])
            self.assertEqual(status["record_count"], 1)
            self.assertEqual(status["success_count"], 1)
            self.assertEqual(status["failure_count"], 0)
            self.assertEqual(first["state"], "recorded")
            self.assertEqual(second["state"], "already_recorded")
            self.assertEqual(first["journal_record_fingerprint_sha256"],
                             second["journal_record_fingerprint_sha256"])
            self.assertEqual(first["learning"]["confidence_before"], 0.5)
            self.assertEqual(first["learning"]["confidence_after"], 0.55)


if __name__ == "__main__":
    unittest.main()
