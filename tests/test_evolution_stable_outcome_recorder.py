from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from skills.evolution.stable_outcome_recorder import (
    ATTESTATION_SCHEMA,
    StableOutcomeRecorder,
    StableOutcomeRecorderError,
)


def fp(payload):
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()).hexdigest()


class FakeOrchestrator:
    def __init__(self, ok=True):
        self.ok = ok

    def verify_current(self, handoff):
        return SimpleNamespace(ok=self.ok)


class FakeCoordinator:
    def __init__(self, request):
        self.request = request

    def prepare_request(self, handoff, *, source_revision, candidate_artifact_sha256):
        assert source_revision == self.request["source_revision"]
        assert candidate_artifact_sha256 == self.request["candidate_artifact_sha256"]
        return deepcopy(self.request)


class FakeJournal:
    def __init__(self):
        self.records = []
        self.confidence = {}

    def status(self):
        return {
            "verification": {"ok": True},
            "candidate_confidence": dict(self.confidence),
            "journal_fingerprint": fp(self.records),
        }

    def append_with_status(self, **kwargs):
        event = fp({
            "candidate_id": kwargs["candidate_id"],
            "proposal_fingerprint": kwargs["proposal_fingerprint"],
            "outcome": kwargs["outcome"],
            "validation_passed": kwargs["validation_passed"],
            "rollback_performed": kwargs["rollback_performed"],
            "evidence": kwargs["evidence"],
        })
        for record in self.records:
            if record["event"] == event:
                return {"record": deepcopy(record), "appended": False}
        before = self.confidence.get(kwargs["candidate_id"], kwargs["starting_confidence"])
        after = min(1.0, before + 0.05) if kwargs["outcome"] == "success" else max(0.0, before - 0.10)
        record = {
            "event": event,
            "record_fingerprint": fp({"event": event, "sequence": len(self.records) + 1}),
            "confidence_before": round(before, 6),
            "confidence_after": round(after, 6),
        }
        self.records.append(record)
        self.confidence[kwargs["candidate_id"]] = record["confidence_after"]
        return {"record": deepcopy(record), "appended": True}


def make_fixture():
    handoff = {
        "stable": {"version": "0.94.0-p16"},
        "next_step": {"instruction": "Record only verified stable validation outcomes."},
        "handoff_fingerprint": "1" * 64,
    }
    request = {
        "request_fingerprint_sha256": "2" * 64,
        "handoff_fingerprint_sha256": "1" * 64,
        "control_state_fingerprint_sha256": "3" * 64,
        "source_revision": "a" * 40,
        "candidate_artifact_sha256": "b" * 64,
        "bounded_test_paths": ["tests/smoke_test_v0940p16_release_integrity.py"],
        "external_gates": [
            "python -m unittest discover -s tests -p 'test_evolution*.py' -v",
            "all tests/smoke_test_v*.py with repository root on PYTHONPATH",
            "exact-packaged-candidate GitHub runtime validation, source snapshot and integration checks before merge",
        ],
    }
    evidence = {
        "schema": "zoeos.evolution-stable-validation-evidence.v1",
        "component_version": "0.1.0",
        "state": "bounded_validation_passed_external_gates_pending",
        "request_fingerprint_sha256": request["request_fingerprint_sha256"],
        "handoff_fingerprint_sha256": request["handoff_fingerprint_sha256"],
        "control_state_fingerprint_sha256": request["control_state_fingerprint_sha256"],
        "source_revision": request["source_revision"],
        "candidate_artifact_sha256": request["candidate_artifact_sha256"],
        "owner_session": {
            "session_id_sha256": "4" * 64,
            "exact_request_fingerprint_confirmed": True,
            "identity_authenticated_by_host": True,
            "identity_authentication_proven_by_coordinator": False,
        },
        "bounded_validation": {
            "passed": True,
            "test_paths": request["bounded_test_paths"],
            "receipt_fingerprint_sha256": "5" * 64,
            "receipt_verification": {"ok": True, "receipt_fingerprint_sha256": "5" * 64},
        },
        "pending_external_gates": request["external_gates"],
        "full_validation_complete": False,
        "learning_hook": {
            "journal_write_performed": False,
            "eligible_only_after_all_gates_verified": True,
            "eligible_now": False,
        },
        "authority": {},
    }
    evidence["evidence_fingerprint_sha256"] = fp(evidence)

    gate_results = [
        {"declaration": declaration, "status": "success", "evidence_ref": f"proof:{i}"}
        for i, declaration in enumerate(request["external_gates"], start=1)
    ]
    attest = {
        "schema": ATTESTATION_SCHEMA,
        "request_fingerprint_sha256": request["request_fingerprint_sha256"],
        "handoff_fingerprint_sha256": request["handoff_fingerprint_sha256"],
        "source_revision": request["source_revision"],
        "candidate_artifact_sha256": request["candidate_artifact_sha256"],
        "validation_evidence_fingerprint_sha256": evidence["evidence_fingerprint_sha256"],
        "gate_results": gate_results,
        "remote_runs": {
            name: {
                "status": "success",
                "run_id": index + 100,
                "source_revision": request["source_revision"],
                "candidate_artifact_sha256": request["candidate_artifact_sha256"],
            }
            for index, name in enumerate(
                ("runtime_validation", "source_snapshot", "surfacecorrect_integration")
            )
        },
    }
    attest["attestation_fingerprint_sha256"] = fp(attest)
    return handoff, request, evidence, attest


class StableOutcomeRecorderTests(unittest.TestCase):
    def recorder(self, request, journal=None, *, current=True):
        return StableOutcomeRecorder(
            Path.cwd(),
            journal or FakeJournal(),
            orchestrator=FakeOrchestrator(current),
            validation_coordinator=FakeCoordinator(request),
        )

    def test_verified_success_records_once_and_replay_is_idempotent(self):
        handoff, request, evidence, attest = make_fixture()
        journal = FakeJournal()
        recorder = self.recorder(request, journal)
        first = recorder.record(handoff, evidence, attest, rollback_performed=False)
        second = recorder.record(handoff, evidence, attest, rollback_performed=False)
        self.assertEqual(first["state"], "recorded")
        self.assertEqual(second["state"], "already_recorded")
        self.assertEqual(first["outcome"], "success")
        self.assertEqual(first["learning"]["confidence_before"], 0.5)
        self.assertEqual(first["learning"]["confidence_after"], 0.55)
        self.assertEqual(len(journal.records), 1)

    def test_failed_external_gate_records_failure_without_caller_outcome(self):
        handoff, request, evidence, attest = make_fixture()
        attest["gate_results"][0]["status"] = "failure"
        attest["attestation_fingerprint_sha256"] = fp(
            {k: v for k, v in attest.items() if k != "attestation_fingerprint_sha256"}
        )
        result = self.recorder(request).record(
            handoff, evidence, attest, rollback_performed=True
        )
        self.assertEqual(result["outcome"], "failure")
        self.assertFalse(result["validation_passed"])
        self.assertEqual(result["learning"]["confidence_after"], 0.4)

    def test_tampered_validation_evidence_is_rejected(self):
        handoff, request, evidence, attest = make_fixture()
        evidence["source_revision"] = "c" * 40
        with self.assertRaisesRegex(
            StableOutcomeRecorderError, "validation_evidence_fingerprint"
        ):
            self.recorder(request).record(
                handoff, evidence, attest, rollback_performed=False
            )

    def test_missing_external_gate_is_rejected(self):
        handoff, request, evidence, attest = make_fixture()
        attest["gate_results"].pop()
        attest["attestation_fingerprint_sha256"] = fp(
            {k: v for k, v in attest.items() if k != "attestation_fingerprint_sha256"}
        )
        with self.assertRaisesRegex(StableOutcomeRecorderError, "gate_count_mismatch"):
            self.recorder(request).record(
                handoff, evidence, attest, rollback_performed=False
            )

    def test_remote_revision_mismatch_is_rejected(self):
        handoff, request, evidence, attest = make_fixture()
        attest["remote_runs"]["runtime_validation"]["source_revision"] = "c" * 40
        attest["attestation_fingerprint_sha256"] = fp(
            {k: v for k, v in attest.items() if k != "attestation_fingerprint_sha256"}
        )
        with self.assertRaisesRegex(StableOutcomeRecorderError, "remote_revision_mismatch"):
            self.recorder(request).record(
                handoff, evidence, attest, rollback_performed=False
            )

    def test_remote_gate_cannot_claim_success_when_one_ci_run_failed(self):
        handoff, request, evidence, attest = make_fixture()
        attest["remote_runs"]["source_snapshot"]["status"] = "failure"
        attest["attestation_fingerprint_sha256"] = fp(
            {k: v for k, v in attest.items() if k != "attestation_fingerprint_sha256"}
        )
        with self.assertRaisesRegex(StableOutcomeRecorderError, "remote_gate_status_mismatch"):
            self.recorder(request).record(
                handoff, evidence, attest, rollback_performed=False
            )

    def test_stale_handoff_is_rejected_before_learning_write(self):
        handoff, request, evidence, attest = make_fixture()
        journal = FakeJournal()
        with self.assertRaisesRegex(StableOutcomeRecorderError, "handoff_not_current"):
            self.recorder(request, journal, current=False).record(
                handoff, evidence, attest, rollback_performed=False
            )
        self.assertEqual(journal.records, [])


if __name__ == "__main__":
    unittest.main()
