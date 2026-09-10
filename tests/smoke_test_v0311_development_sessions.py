"""Offline smoke/integrity tests for provenance-bound development sessions."""
import json
import tempfile
import unittest
from pathlib import Path

from zoeos_integration.development_sessions import (
    DevelopmentSessionError,
    DevelopmentSessionReviewHold,
    DevelopmentSessionStale,
    DevelopmentSessionStore,
)

BASE_REV = "4efcac6c086bbb93c7100661a329d267465867b0"
BASE_FINGERPRINT = "a" * 64
ARTIFACT_SHA = "b" * 64


class DevelopmentSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = DevelopmentSessionStore(self.root)
        self.store.create(
            session_id="build-loop-0311",
            base_version="0.31.0",
            base_revision=BASE_REV,
            baseline_fingerprint=BASE_FINGERPRINT,
            candidate_id="persist_verified_development_sessions",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_development_sessions(self):
        self.store.advance_phase("implementation")
        state = self.store.record_outcome(
            outcome="success",
            step="implementation",
            checks=["compile", "test_development_sessions", "compile"],
            artifact_sha256=ARTIFACT_SHA,
        )
        reloaded = DevelopmentSessionStore(self.root).load()
        self.assertEqual(state, reloaded)
        self.assertEqual(reloaded["completed_checks"], ["compile", "test_development_sessions"])
        self.assertEqual(json.loads(self.store.path.read_text())["state_sha256"], reloaded["state_sha256"])
        self.assertFalse(any(self.store.path.parent.glob("*.tmp")))

    def test_development_session_provenance(self):
        resumed = self.store.resume(
            expected_base_revision=BASE_REV,
            expected_baseline_fingerprint=BASE_FINGERPRINT,
        )
        self.assertEqual(resumed["candidate_id"], "persist_verified_development_sessions")
        with self.assertRaises(DevelopmentSessionStale):
            self.store.resume(
                expected_base_revision="1" * 40,
                expected_baseline_fingerprint=BASE_FINGERPRINT,
            )
        with self.assertRaises(DevelopmentSessionStale):
            self.store.resume(
                expected_base_revision=BASE_REV,
                expected_baseline_fingerprint="2" * 64,
            )

        tampered = json.loads(self.store.path.read_text())
        tampered["candidate_id"] = "tampered"
        self.store.path.write_text(json.dumps(tampered))
        with self.assertRaisesRegex(DevelopmentSessionError, "state_integrity_mismatch"):
            self.store.load()

    def test_review_requires_successful_validation_evidence(self):
        self.store.advance_phase("implementation")
        self.store.record_outcome(outcome="success", step="implementation", checks=["compile"])
        self.store.advance_phase("validation")
        with self.assertRaisesRegex(DevelopmentSessionError, "successful_validation_evidence_required"):
            self.store.advance_phase("review")
        with self.assertRaisesRegex(DevelopmentSessionError, "validation_success_requires_artifact_sha256"):
            self.store.record_outcome(outcome="success", step="validation", checks=["smoke"])

    def test_development_session_review_hold(self):
        self.store.advance_phase("implementation")
        self.store.record_outcome(
            outcome="success", step="implementation", checks=["compile"], artifact_sha256=ARTIFACT_SHA
        )
        self.store.advance_phase("validation")
        self.store.record_outcome(
            outcome="success",
            step="validation",
            checks=["test_development_sessions", "test_development_session_provenance", "test_development_session_review_hold"],
            artifact_sha256=ARTIFACT_SHA,
        )
        self.store.advance_phase("review")
        with self.assertRaises(DevelopmentSessionReviewHold):
            self.store.advance_phase("promotion")
        self.assertEqual(self.store.learning_summary()["next_safe_action"], "hold_for_review")
        self.store.approve_review()
        self.assertEqual(self.store.advance_phase("promotion")["phase"], "promotion")
        self.assertEqual(self.store.advance_phase("complete")["phase"], "complete")
        with self.assertRaisesRegex(DevelopmentSessionError, "session_terminal"):
            self.store.record_outcome(outcome="success", step="validation", checks=["duplicate"], artifact_sha256=ARTIFACT_SHA)

    def test_failed_attempt_is_retained_as_learning_signal(self):
        state = self.store.record_outcome(
            outcome="failure",
            step="preflight",
            checks=["compile"],
            reason="baseline drift detected",
        )
        self.assertEqual(state["last_outcome"], "failure")
        summary = self.store.learning_summary()
        self.assertEqual(summary["failed_attempts"], 1)
        self.assertEqual(summary["next_safe_action"], "repair_failed_step")
        self.assertEqual(summary["failure_reason"], "baseline drift detected")

    def test_path_escape_and_symlink_are_rejected(self):
        with self.assertRaises(DevelopmentSessionError):
            DevelopmentSessionStore(self.root, "../outside.json")
        outside = self.root.parent / "outside-session.json"
        link = self.root / "linked.json"
        link.symlink_to(outside)
        try:
            with self.assertRaisesRegex(DevelopmentSessionError, "symlink"):
                DevelopmentSessionStore(self.root, "linked.json").load()
        finally:
            link.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
