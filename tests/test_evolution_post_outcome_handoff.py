from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.post_outcome_handoff import (
    PostOutcomeHandoffCoordinator,
    PostOutcomeHandoffError,
)
from skills.evolution.snapshot_bound_proposal import SnapshotBoundProposalPreparer
from skills.evolution.stable_outcome_recorder import OUTCOME_SCHEMA


ROOT = Path(__file__).resolve().parents[1]


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def candidate(candidate_id, benefit):
    return {
        "candidate_id": candidate_id,
        "title": candidate_id,
        "summary": "One bounded post-outcome improvement.",
        "benefit": benefit,
        "confidence": 0.80,
        "reversibility": 0.95,
        "testability": 1.0,
        "risk": 0.10,
        "required_tests": ["tests/test_evolution_post_outcome_handoff.py"],
        "rollback_plan": "Revert the isolated additive post-outcome component.",
        "touches_invariants": [],
    }


def make_outcome(journal: EvolutionJournal, *, success=True):
    candidate_id = "stable-step:0.94.0-p17:fixture"
    proposal_fingerprint = "1" * 64
    source_revision = "a" * 40
    candidate_digest = "b" * 64
    handoff_fingerprint = "c" * 64
    validation_fingerprint = "d" * 64
    attestation_fingerprint = "e" * 64
    failed = not success
    journal_result = journal.append_with_status(
        candidate_id=candidate_id,
        proposal_fingerprint=proposal_fingerprint,
        outcome="success" if success else "failure",
        validation_passed=success,
        rollback_performed=failed,
        starting_confidence=0.5,
        evidence={
            "source": "stable_validation_v1",
            "stable_version": "0.94.0-p17",
            "source_revision": source_revision,
            "candidate_artifact_sha256": candidate_digest,
            "handoff_fingerprint": handoff_fingerprint,
            "validation_evidence_fingerprint": validation_fingerprint,
            "external_attestation_fingerprint": attestation_fingerprint,
            "failed_gate_count": 0 if success else 1,
            "failed_gate_fingerprint": "f" * 64,
        },
    )
    record = journal_result["record"]
    status = journal.status()
    packet = {
        "schema": OUTCOME_SCHEMA,
        "component_version": "0.1.0",
        "state": "recorded",
        "candidate_id": candidate_id,
        "proposal_fingerprint_sha256": proposal_fingerprint,
        "outcome": "success" if success else "failure",
        "validation_passed": success,
        "rollback_performed": failed,
        "source_revision": source_revision,
        "candidate_artifact_sha256": candidate_digest,
        "handoff_fingerprint_sha256": handoff_fingerprint,
        "validation_evidence_fingerprint_sha256": validation_fingerprint,
        "external_attestation_fingerprint_sha256": attestation_fingerprint,
        "journal_record_fingerprint_sha256": record["record_fingerprint"],
        "journal_fingerprint_sha256": status["journal_fingerprint"],
        "learning": {
            "journal_write_performed": True,
            "idempotent_replay": False,
            "confidence_before": record["confidence_before"],
            "confidence_after": record["confidence_after"],
        },
        "authority": {
            "bounded_verified_learning_write": True,
            "may_edit_source": False,
            "may_execute_commands": False,
            "may_approve": False,
            "may_self_approve": False,
            "may_commit": False,
            "may_push": False,
            "may_merge": False,
            "may_deploy": False,
            "may_promote": False,
        },
    }
    packet["outcome_fingerprint_sha256"] = fingerprint(packet)
    return packet


class PostOutcomeHandoffCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.journal = EvolutionJournal(Path(self.tmp.name) / "journal.json")
        self.coordinator = PostOutcomeHandoffCoordinator(ROOT, self.journal)
        self.candidates = [candidate("next_a", 0.75), candidate("next_b", 0.70)]

    def tearDown(self):
        self.tmp.cleanup()

    def test_success_regenerates_learning_handoff_and_prepares_bounded_proposal(self):
        outcome = make_outcome(self.journal, success=True)
        packet = self.coordinator.prepare(
            outcome,
            observations=[],
            candidates=self.candidates,
            component_version="0.94.0-p18-test",
            context={"purpose": "post_outcome_followup"},
        )
        self.assertEqual(packet["state"], "next_proposal_prepared")
        self.assertEqual(packet["next_action"], "owner_review_required_before_any_execution")
        self.assertEqual(
            packet["journal_fingerprint_sha256"],
            self.journal.status()["journal_fingerprint"],
        )
        self.assertEqual(
            packet["stable_handoff"]["learning"]["snapshot"],
            packet["learning_snapshot"],
        )
        preparation = packet["proposal_preparation"]
        self.assertTrue(
            SnapshotBoundProposalPreparer.verify_current(
                preparation, self.journal
            ).ok
        )
        context = preparation["proposal"]["context"]
        self.assertEqual(
            context["verified_outcome_fingerprint_sha256"],
            outcome["outcome_fingerprint_sha256"],
        )
        self.assertEqual(
            context["verified_stable_handoff_fingerprint_sha256"],
            packet["stable_handoff"]["handoff_fingerprint"],
        )
        self.assertEqual(context["evidence_source"], "verified_stable_outcome_followup")
        self.assertTrue(self.coordinator.verify_current(packet, outcome).ok)
        self.assertTrue(all(value is False for value in packet["authority"].values()))

    def test_failure_stops_for_review_instead_of_auto_preparing(self):
        outcome = make_outcome(self.journal, success=False)
        packet = self.coordinator.prepare(
            outcome,
            observations=[],
            candidates=self.candidates,
            component_version="0.94.0-p18-test",
        )
        self.assertEqual(packet["state"], "review_required_after_failure")
        self.assertEqual(
            packet["next_action"],
            "review_failure_before_preparing_another_candidate",
        )
        self.assertIsNone(packet["proposal_preparation"])
        self.assertTrue(self.coordinator.verify_current(packet, outcome).ok)

    def test_tampered_outcome_is_rejected(self):
        outcome = make_outcome(self.journal, success=True)
        outcome["source_revision"] = "9" * 40
        with self.assertRaisesRegex(
            PostOutcomeHandoffError, "post_outcome_fingerprint_mismatch"
        ):
            self.coordinator.prepare(
                outcome,
                observations=[],
                candidates=self.candidates,
                component_version="0.94.0-p18-test",
            )

    def test_outcome_becomes_stale_after_new_learning_write(self):
        outcome = make_outcome(self.journal, success=True)
        self.journal.append(
            candidate_id="other-candidate",
            proposal_fingerprint="2" * 64,
            outcome="success",
            validation_passed=True,
            rollback_performed=False,
            starting_confidence=0.5,
            evidence={"source": "test"},
        )
        with self.assertRaisesRegex(PostOutcomeHandoffError, "post_outcome_journal_stale"):
            self.coordinator.prepare(
                outcome,
                observations=[],
                candidates=self.candidates,
                component_version="0.94.0-p18-test",
            )

    def test_tampered_prepared_packet_fails_current_verification(self):
        outcome = make_outcome(self.journal, success=True)
        packet = self.coordinator.prepare(
            outcome,
            observations=[],
            candidates=self.candidates,
            component_version="0.94.0-p18-test",
        )
        tampered = copy.deepcopy(packet)
        tampered["next_action"] = "execute_without_review"
        verification = self.coordinator.verify_current(tampered, outcome)
        self.assertFalse(verification.ok)
        self.assertIn("post_outcome_packet_fingerprint_mismatch", verification.reasons)


if __name__ == "__main__":
    unittest.main()
