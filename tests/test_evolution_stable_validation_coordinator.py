from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from skills.evolution.stable_validation_coordinator import (
    StableStepValidationCoordinator,
    StableValidationCoordinatorError,
)


class _Verification:
    def __init__(self, ok: bool = True):
        self.ok = ok


class _Orchestrator:
    def __init__(self, ok: bool = True):
        self.ok = ok
        self.calls = 0

    def verify_current(self, handoff):
        self.calls += 1
        return _Verification(self.ok)


def _handoff(plan=None):
    validation = plan or [
        "python -m unittest tests.test_evolution_stable_step_orchestrator -v",
        "python tests/smoke_test_v0940p15_release_integrity.py",
        "python tests/smoke_test_v0940p14_release_integrity.py",
        "all tests/smoke_test_v*.py with repository root on PYTHONPATH",
        "exact-packaged-candidate GitHub runtime validation, source snapshot and integration checks before merge",
    ]
    return {
        "schema": "zoeos.evolution-stable-step-handoff.v1",
        "handoff_fingerprint": "1" * 64,
        "stable": {
            "version": "0.94.0-p15",
            "artifact": "releases/v0.94.0-p15/ZoeOS_v0.94.0-p15_stable_step.json",
            "artifact_sha256": "2" * 64,
            "required_validation": deepcopy(validation),
            "control_state": {"state_fingerprint": "3" * 64},
        },
        "next_step": {
            "required_validation": deepcopy(validation),
            "validation_executed": False,
        },
    }


class StableValidationCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.orchestrator = _Orchestrator()

    def tearDown(self):
        self.temporary.cleanup()

    def coordinator(self, *, executor=None, verifier=None, orchestrator=None):
        return StableStepValidationCoordinator(
            self.root,
            orchestrator=orchestrator or self.orchestrator,
            executor=executor or Mock(),
            receipt_verifier=verifier or Mock(),
        )

    def test_prepare_request_is_deterministic_and_splits_bounded_from_external_gates(self):
        coordinator = self.coordinator()
        first = coordinator.prepare_request(
            _handoff(), source_revision="a" * 40, candidate_artifact_sha256="b" * 64
        )
        second = coordinator.prepare_request(
            _handoff(), source_revision="a" * 40, candidate_artifact_sha256="b" * 64
        )
        self.assertEqual(first, second)
        self.assertEqual(
            first["bounded_test_paths"],
            [
                "tests/smoke_test_v0940p14_release_integrity.py",
                "tests/smoke_test_v0940p15_release_integrity.py",
            ],
        )
        self.assertEqual(len(first["external_gates"]), 3)
        self.assertTrue(first["owner_confirmation"]["host_must_authenticate_owner_session"])
        self.assertFalse(first["owner_confirmation"]["coordinator_authenticates_identity"])
        self.assertFalse(first["learning_hook"]["eligible_now"])

    def test_prepare_request_rejects_stale_handoff(self):
        coordinator = self.coordinator(orchestrator=_Orchestrator(False))
        with self.assertRaisesRegex(StableValidationCoordinatorError, "handoff_not_current"):
            coordinator.prepare_request(
                _handoff(), source_revision="a" * 40, candidate_artifact_sha256="b" * 64
            )

    def test_unknown_validation_entry_fails_closed(self):
        coordinator = self.coordinator()
        with self.assertRaisesRegex(StableValidationCoordinatorError, "unknown_entry"):
            coordinator.prepare_request(
                _handoff(["python tests/smoke_test_v0940p15_release_integrity.py", "curl example.invalid"]),
                source_revision="a" * 40,
                candidate_artifact_sha256="b" * 64,
            )

    def test_tampered_request_is_rejected_before_execution(self):
        executor = Mock()
        coordinator = self.coordinator(executor=executor)
        handoff = _handoff()
        request = coordinator.prepare_request(
            handoff, source_revision="a" * 40, candidate_artifact_sha256="b" * 64
        )
        request["source_revision"] = "c" * 40
        with self.assertRaisesRegex(StableValidationCoordinatorError, "fingerprint_mismatch"):
            coordinator.execute_confirmed(
                handoff,
                request,
                confirmed_request_fingerprint=request["request_fingerprint_sha256"],
                owner_session_id="owner-session-1",
            )
        executor.assert_not_called()

    def test_wrong_owner_confirmation_fails_before_execution(self):
        executor = Mock()
        coordinator = self.coordinator(executor=executor)
        handoff = _handoff()
        request = coordinator.prepare_request(
            handoff, source_revision="a" * 40, candidate_artifact_sha256="b" * 64
        )
        with self.assertRaisesRegex(StableValidationCoordinatorError, "owner_confirmation_mismatch"):
            coordinator.execute_confirmed(
                handoff,
                request,
                confirmed_request_fingerprint="0" * 64,
                owner_session_id="owner-session-1",
            )
        executor.assert_not_called()

    def test_confirmed_request_delegates_only_bounded_tests_and_returns_sealed_pending_evidence(self):
        captured = {}

        def executor(root, **kwargs):
            captured.update(kwargs)
            return {"fingerprint_sha256": "d" * 64, "all_passed": True}

        def verifier(root, receipt, **kwargs):
            self.assertEqual(receipt["fingerprint_sha256"], "d" * 64)
            self.assertEqual(kwargs["expected_test_paths"], [
                "tests/smoke_test_v0940p14_release_integrity.py",
                "tests/smoke_test_v0940p15_release_integrity.py",
            ])
            return {
                "ok": True,
                "blockers": [],
                "receipt_fingerprint_sha256": "d" * 64,
                "tests_executed": True,
            }

        coordinator = self.coordinator(executor=executor, verifier=verifier)
        handoff = _handoff()
        request = coordinator.prepare_request(
            handoff, source_revision="a" * 40, candidate_artifact_sha256="b" * 64
        )
        evidence = coordinator.execute_confirmed(
            handoff,
            request,
            confirmed_request_fingerprint=request["request_fingerprint_sha256"],
            owner_session_id="owner-session-1",
        )
        self.assertEqual(captured["source_revision"], "a" * 40)
        self.assertEqual(captured["package_fingerprint_sha256"], "1" * 64)
        self.assertEqual(captured["candidate_artifact_sha256"], "b" * 64)
        self.assertEqual(captured["test_paths"], request["bounded_test_paths"])
        self.assertTrue(evidence["bounded_validation"]["passed"])
        self.assertFalse(evidence["full_validation_complete"])
        self.assertEqual(len(evidence["pending_external_gates"]), 3)
        self.assertFalse(evidence["learning_hook"]["eligible_now"])
        self.assertFalse(evidence["learning_hook"]["journal_write_performed"])
        self.assertFalse(evidence["owner_session"]["identity_authentication_proven_by_coordinator"])
        self.assertEqual(len(evidence["evidence_fingerprint_sha256"]), 64)

    def test_receipt_verification_failure_does_not_create_success_evidence(self):
        executor = Mock(return_value={"fingerprint_sha256": "d" * 64})
        verifier = Mock(return_value={"ok": False, "blockers": ["receipt_fingerprint_mismatch"]})
        coordinator = self.coordinator(executor=executor, verifier=verifier)
        handoff = _handoff()
        request = coordinator.prepare_request(
            handoff, source_revision="a" * 40, candidate_artifact_sha256="b" * 64
        )
        with self.assertRaisesRegex(StableValidationCoordinatorError, "receipt_not_verified"):
            coordinator.execute_confirmed(
                handoff,
                request,
                confirmed_request_fingerprint=request["request_fingerprint_sha256"],
                owner_session_id="owner-session-1",
            )


if __name__ == "__main__":
    unittest.main()
