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
    REQUIRED_CHECKS,
)

BASE_REV = "4efcac6c086bbb93c7100661a329d267465867b0"
BASE_FINGERPRINT = "a" * 64
ARTIFACT_SHA = "b" * 64
PACKAGE_FINGERPRINT = "c" * 64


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
            package_fingerprint=PACKAGE_FINGERPRINT,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def enter_validation(self):
        self.store.advance_phase("implementation")
        self.store.advance_phase("validation")

    def enter_review(self):
        self.enter_validation()
        self.store.record_outcome(outcome="success", step="validation",
                                  checks=REQUIRED_CHECKS, artifact_sha256=ARTIFACT_SHA)
        self.store.advance_phase("review")

    def test_same_baseline_different_package_is_stale_after_restart(self):
        restarted = DevelopmentSessionStore(self.root)
        before = restarted.path.read_bytes()
        with self.assertRaisesRegex(DevelopmentSessionStale, "package_fingerprint"):
            restarted.resume(expected_base_revision=BASE_REV,
                             expected_baseline_fingerprint=BASE_FINGERPRINT,
                             expected_package_fingerprint="d" * 64)
        self.assertEqual(restarted.path.read_bytes(), before)
        state = restarted.resume(expected_base_revision=BASE_REV,
                                 expected_baseline_fingerprint=BASE_FINGERPRINT,
                                 expected_package_fingerprint=PACKAGE_FINGERPRINT)
        self.assertEqual(state["package_fingerprint"], PACKAGE_FINGERPRINT)

    def test_review_cannot_be_disabled(self):
        for value in (False, 0, 1, "yes", None):
            with self.subTest(value=value):
                store = DevelopmentSessionStore(self.root, "other.json")
                with self.assertRaisesRegex(DevelopmentSessionReviewHold, "review_is_mandatory"):
                    store.create(session_id="other", base_version="0.31.0",
                                 base_revision=BASE_REV, baseline_fingerprint=BASE_FINGERPRINT,
                                 candidate_id="persist_verified_development_sessions",
                                 package_fingerprint=PACKAGE_FINGERPRINT, review_required=value)
                self.assertFalse(store.path.exists())

    def test_early_validation_does_not_open_review(self):
        for phase in ("preflight", "implementation"):
            with self.subTest(phase=phase):
                if phase == "implementation":
                    self.store.advance_phase(phase)
                before = self.store.path.read_bytes()
                with self.assertRaisesRegex(DevelopmentSessionError, "validation_only_in_validation_phase"):
                    self.store.record_outcome(outcome="success", step="validation",
                                              checks=REQUIRED_CHECKS, artifact_sha256=ARTIFACT_SHA)
                self.assertEqual(self.store.path.read_bytes(), before)
        self.store.advance_phase("validation")
        with self.assertRaisesRegex(DevelopmentSessionError, "successful_validation_evidence_required"):
            self.store.advance_phase("review")

    def test_validation_requires_every_declared_check_on_one_artifact(self):
        self.enter_validation()
        before = self.store.path.read_bytes()
        for checks in (["placeholder"], *[REQUIRED_CHECKS - {check} for check in REQUIRED_CHECKS]):
            with self.subTest(checks=checks):
                with self.assertRaisesRegex(DevelopmentSessionError, "required_validation_checks_missing"):
                    self.store.record_outcome(outcome="success", step="validation",
                                              checks=checks, artifact_sha256=ARTIFACT_SHA)
                self.assertEqual(self.store.path.read_bytes(), before)
        state = self.store.record_outcome(outcome="success", step="validation",
                                          checks=REQUIRED_CHECKS, artifact_sha256=ARTIFACT_SHA)
        self.assertEqual(state["attempt_history"][-1]["phase"], "validation")
        self.assertEqual(self.store.advance_phase("review")["phase"], "review")

    def test_validation_failure_supersedes_earlier_success(self):
        self.enter_validation()
        self.store.record_outcome(outcome="success", step="validation",
                                  checks=REQUIRED_CHECKS, artifact_sha256=ARTIFACT_SHA)
        self.store.record_outcome(outcome="failure", step="validation", reason="regression")
        with self.assertRaisesRegex(DevelopmentSessionError, "successful_validation_evidence_required"):
            self.store.advance_phase("review")
        self.store.record_outcome(outcome="success", step="validation",
                                  checks=REQUIRED_CHECKS, artifact_sha256="e" * 64)
        self.assertEqual(self.store.advance_phase("review")["phase"], "review")

    def test_later_failure_invalidates_approval_across_restart(self):
        self.enter_review()
        self.store.approve_review()
        self.store.record_outcome(outcome="failure", step="review", reason="regression found")
        restarted = DevelopmentSessionStore(self.root)
        self.assertEqual(restarted.load()["review_status"], "pending")
        self.assertIsNone(restarted.load()["approved_sequence"])
        with self.assertRaises(DevelopmentSessionReviewHold):
            restarted.advance_phase("promotion")
        with self.assertRaisesRegex(DevelopmentSessionError, "latest_outcome_must_be_success"):
            restarted.approve_review()
        restarted.record_outcome(outcome="success", step="review", checks=["review_recheck"])
        restarted.approve_review()
        self.assertEqual(restarted.advance_phase("promotion")["phase"], "promotion")

    def test_new_success_requires_fresh_approval_too(self):
        self.enter_review()
        self.store.approve_review()
        self.store.record_outcome(outcome="success", step="review", checks=["additional_review"])
        with self.assertRaises(DevelopmentSessionReviewHold):
            self.store.advance_phase("promotion")
        self.store.approve_review()
        self.assertEqual(self.store.advance_phase("promotion")["phase"], "promotion")

    def test_changed_artifact_cannot_reuse_validation(self):
        self.enter_review()
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(DevelopmentSessionError, "validated_artifact_mismatch"):
            self.store.record_outcome(outcome="success", step="review", checks=["review"],
                                      artifact_sha256="e" * 64)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_duplicate_success_and_failure_do_not_consume_history(self):
        for outcome in ("success", "failure"):
            args = dict(outcome=outcome, step="preflight", checks=["b", "a"],
                        reason="failed" if outcome == "failure" else None)
            self.store.record_outcome(**args)
            before = self.store.path.read_bytes()
            counts = self.store.learning_summary()
            for _ in range(65):
                with self.assertRaisesRegex(DevelopmentSessionError, "duplicate_outcome"):
                    DevelopmentSessionStore(self.root).record_outcome(**{**args, "checks": ["a", "b", "a"]})
            self.assertEqual(self.store.path.read_bytes(), before)
            self.assertEqual(self.store.learning_summary(), counts)

    def test_rejection_is_persisted_as_failed_attempt(self):
        self.enter_review()
        self.store.approve_review()
        state = self.store.reject_review("missing regression coverage")
        restarted = DevelopmentSessionStore(self.root)
        self.assertEqual(restarted.load(), state)
        self.assertEqual(state["review_status"], "rejected")
        self.assertEqual(state["last_outcome"], "failure")
        self.assertEqual(state["attempt_history"][-1]["step"], "review")
        self.assertEqual(restarted.learning_summary()["failed_attempts"], 1)
        before = restarted.path.read_bytes()
        with self.assertRaisesRegex(DevelopmentSessionError, "duplicate_outcome"):
            restarted.reject_review("missing regression coverage")
        self.assertEqual(restarted.path.read_bytes(), before)
        with self.assertRaises(DevelopmentSessionReviewHold):
            restarted.advance_phase("promotion")

    def test_public_api_cannot_reseal_arbitrary_state(self):
        before = self.store.path.read_bytes()
        forged = self.store.load()
        forged.update(phase="complete", review_status="approved")
        with self.assertRaises(AttributeError):
            self.store.save(forged)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.load()["phase"], "preflight")

    def test_empty_and_dot_paths_are_rejected_before_writes(self):
        before = sorted(str(p) for p in self.root.rglob("*"))
        for path in ("", ".", "./", Path(".")):
            with self.subTest(path=path):
                with self.assertRaisesRegex(DevelopmentSessionError, "unsafe_state_path"):
                    DevelopmentSessionStore(self.root, path)
        self.assertEqual(sorted(str(p) for p in self.root.rglob("*")), before)

    def test_manifest_checks_and_backlog_identity_match(self):
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / "DEVELOPMENT_SESSION_MANIFEST.json").read_text())
        backlog = json.loads((root / "NEXT_STEP_CAPABILITY_BACKLOG.json").read_text())
        self.assertEqual(set(manifest["required_checks"]), REQUIRED_CHECKS)
        self.assertEqual(manifest["candidate_id"], self.store.load()["candidate_id"])
        self.assertIn(manifest["candidate_id"], [item["proposal_id"] for item in backlog["candidates"]])

    def test_materialized_proposal_is_fresh(self):
        from zoeos_integration.next_step_proposal import verify_next_step_proposal
        root = Path(__file__).resolve().parents[1]
        self.assertTrue(verify_next_step_proposal(root)["ok"])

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
            expected_package_fingerprint=PACKAGE_FINGERPRINT,
            expected_base_revision=BASE_REV,
            expected_baseline_fingerprint=BASE_FINGERPRINT,
        )
        self.assertEqual(resumed["candidate_id"], "persist_verified_development_sessions")
        with self.assertRaises(DevelopmentSessionStale):
            self.store.resume(
                expected_package_fingerprint=PACKAGE_FINGERPRINT,
                expected_base_revision="1" * 40,
                expected_baseline_fingerprint=BASE_FINGERPRINT,
            )
        with self.assertRaises(DevelopmentSessionStale):
            self.store.resume(
                expected_package_fingerprint=PACKAGE_FINGERPRINT,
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
