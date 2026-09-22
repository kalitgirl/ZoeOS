"""Owner-review evidence for snapshot-bound prepared Evolution changes."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import test_evolution_executor as fixtures
from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.service import EvolutionRunner
from zoeos_integration.evolution_review import (
    EvolutionOwnerReviewCoordinator,
    EvolutionOwnerReviewError,
    EvolutionOwnerReviewPacket,
    SCHEMA,
)
from zoeos_integration.zoecode_host import ZoeCodeHost


REQUIREMENT = "Compile fixture source"
BINDINGS = {REQUIREMENT: ["python_compile"]}


class EvolutionOwnerReviewTests(unittest.TestCase):
    git = fixtures.ExecutorRegistrationTests.git
    commit = fixtures.ExecutorRegistrationTests.commit

    def setUp(self):
        fixtures.ExecutorRegistrationTests.setUp(self)
        candidates = [{
            "candidate_id": "owner_review_fixture",
            "title": "Improve fixture greeting",
            "summary": "Update the isolated greeting source.",
            "benefit": .7,
            "confidence": .8,
            "reversibility": 1.,
            "testability": 1.,
            "risk": .1,
            "required_tests": [REQUIREMENT],
            "rollback_plan": "Revert the greeting change.",
            "touches_invariants": [],
        }]
        (self.root / "skills/evolution/candidates.json").write_text(json.dumps(candidates))
        self.base = self.commit()
        self.runner = EvolutionRunner(self.root)
        self.preparation = self.runner.execute({"action": "prepare"})["preparation"]
        self.host = ZoeCodeHost(self.root, model=self.model, required_test_bindings=BINDINGS)
        self.review = EvolutionOwnerReviewCoordinator(self.host)

    def preview(self):
        return self.review.preview(
            self.preparation, repository=fixtures.REPO, declared_paths=["app.py"],
        )

    def test_review_packet_binds_stored_preview_lineage_edits_and_trusted_coverage(self):
        preview = self.preview()
        packet = preview["evolution_owner_review"]
        binding = preview["evolution_binding"]
        self.assertEqual(packet["schema"], SCHEMA)
        self.assertEqual(packet["review_state"], "ready_for_owner_review")
        self.assertEqual(packet["request_id"], preview["request_id"])
        self.assertEqual(packet["stored_preview_sha256"], preview["host_apply"]["preview_sha256"])
        self.assertEqual(packet["candidate"]["candidate_id"], "owner_review_fixture")
        self.assertEqual(packet["lineage"]["preparation_fingerprint"], self.preparation["preparation_fingerprint"])
        self.assertEqual(packet["lineage"]["proposal_fingerprint"],
                         self.preparation["proposal"]["evolution_proposal_fingerprint"])
        self.assertEqual(packet["proposed_edits"][0]["path"], "app.py")
        self.assertNotIn("content", packet["proposed_edits"][0])
        self.assertFalse(packet["content_included"])
        self.assertFalse(packet["test_execution_performed"])
        self.assertEqual(packet["trusted_test_coverage"], [{
            "requirement": REQUIREMENT,
            "trusted_test_ids": ["python_compile"],
            "preview_test_ids": ["python_compile"],
            "coverage_complete": True,
            "execution_state": "declared_trusted_not_executed",
        }])
        self.assertTrue(all(value is False for value in packet["authority"].values()))
        self.assertTrue(EvolutionOwnerReviewPacket.verify(packet, binding, preview))
        self.assertNotIn(self.model.content, json.dumps(packet, sort_keys=True))

    def test_tampered_review_packet_fails_deterministic_replay(self):
        preview = self.preview()
        packet = deepcopy(preview["evolution_owner_review"])
        packet["trusted_test_coverage"][0]["execution_state"] = "passed"
        self.assertFalse(EvolutionOwnerReviewPacket.verify(
            packet, preview["evolution_binding"], preview,
        ))
        packet = deepcopy(preview["evolution_owner_review"])
        packet["proposed_edits"][0]["proposed_sha256"] = "0" * 64
        self.assertFalse(EvolutionOwnerReviewPacket.verify(
            packet, preview["evolution_binding"], preview,
        ))

    def test_wrong_review_fingerprint_blocks_before_existing_apply_and_can_retry(self):
        preview = self.preview()
        with patch.object(self.host, "apply", side_effect=AssertionError("apply delegated")):
            with self.assertRaisesRegex(EvolutionOwnerReviewError, "fingerprint_mismatch"):
                self.review.apply(preview["request_id"], review_fingerprint="0" * 64, confirmed=True)
        self.assertEqual(self.review.pending_count(), 1)
        with patch.object(self.host, "apply", return_value={"ok": True, "delegated": True}) as delegated:
            result = self.review.apply(
                preview["request_id"],
                review_fingerprint=preview["evolution_owner_review"]["review_fingerprint"],
                confirmed=True,
            )
        self.assertEqual(result, {"ok": True, "delegated": True})
        delegated.assert_called_once_with(preview["request_id"], confirmed=True)
        self.assertEqual(self.review.pending_count(), 0)

    def test_explicit_confirmation_and_expiry_are_required(self):
        preview = self.preview()
        with self.assertRaisesRegex(EvolutionOwnerReviewError, "explicit_owner_review_confirmation"):
            self.review.apply(
                preview["request_id"],
                review_fingerprint=preview["evolution_owner_review"]["review_fingerprint"],
                confirmed=False,
            )
        self.assertEqual(self.review.pending_count(), 1)
        self.review._clock = lambda: preview["evolution_owner_review"]["expires_at"] + 1
        with self.assertRaisesRegex(EvolutionOwnerReviewError, "not_found_or_expired"):
            self.review.apply(
                preview["request_id"],
                review_fingerprint=preview["evolution_owner_review"]["review_fingerprint"],
                confirmed=True,
            )

    def test_confirmed_exact_review_delegates_to_real_staged_executor(self):
        preview = self.preview()
        result = self.review.apply(
            preview["request_id"],
            review_fingerprint=preview["evolution_owner_review"]["review_fingerprint"],
            confirmed=True,
        )
        self.assertTrue(result["ok"] and result["applied"], result)
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit")
        self.assertEqual((self.root / "app.py").read_text(), self.model.content)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_packet_rejects_false_test_execution_claim(self):
        preview = self.host.preview_prepared_evolution(
            self.preparation, repository=fixtures.REPO, declared_paths=["app.py"],
        )
        preview["test_preview"][0]["execution_performed"] = True
        with self.assertRaisesRegex(EvolutionOwnerReviewError, "execution_claim_invalid"):
            EvolutionOwnerReviewPacket.build(preview["evolution_binding"], preview)


if __name__ == "__main__":
    unittest.main()
