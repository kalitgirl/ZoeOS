from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.post_outcome_handoff import PostOutcomeHandoffCoordinator
from skills.evolution.stable_outcome_recorder import StableOutcomeRecorder
from tests.test_evolution_stable_outcome_recorder import (
    FakeCoordinator,
    FakeOrchestrator,
    make_fixture,
)

ROOT = Path(__file__).resolve().parents[1]


class PostOutcomeHandoffTests(unittest.TestCase):
    def test_verified_record_refreshes_state_and_prepares_proposal(self):
        with tempfile.TemporaryDirectory() as td:
            journal = EvolutionJournal(Path(td) / "journal.json")
            handoff, request, evidence, attestations = make_fixture()
            recorder = StableOutcomeRecorder(
                ROOT,
                journal,
                orchestrator=FakeOrchestrator(True),
                validation_coordinator=FakeCoordinator(request),
            )
            outcome = recorder.record(
                handoff,
                evidence,
                attestations,
                rollback_performed=False,
            )
            candidates = [{
                "candidate_id": "next_a",
                "title": "Next bounded improvement",
                "summary": "Prepare one reviewable follow-up.",
                "benefit": 0.75,
                "confidence": 0.80,
                "reversibility": 0.95,
                "testability": 1.0,
                "risk": 0.10,
                "required_tests": ["tests/test_evolution_post_outcome_handoff.py"],
                "rollback_plan": "Revert the isolated additive component.",
                "touches_invariants": [],
            }]
            coordinator = PostOutcomeHandoffCoordinator(ROOT, journal)
            packet = coordinator.prepare(
                outcome,
                observations=[],
                candidates=candidates,
                component_version="0.94.0-p18-test",
            )
            self.assertEqual(packet["state"], "next_proposal_prepared")
            self.assertEqual(
                packet["learning_snapshot"],
                packet["stable_handoff"]["learning"]["snapshot"],
            )
            self.assertTrue(coordinator.verify_current(packet, outcome).ok)
            self.assertTrue(all(value is False for value in packet["authority"].values()))


if __name__ == "__main__":
    unittest.main()
