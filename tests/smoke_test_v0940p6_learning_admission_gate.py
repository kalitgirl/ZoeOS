"""Regression tests for the review-only safe-step learning admission gate."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.safe_step_evidence_recorder import build_candidate_update
from zoeos_integration.safe_step_evidence_receipt_verifier import verify_candidate_update

MODULE = "zoeos_integration.safe_step_learning_admission"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


class LearningAdmissionGateTests(unittest.TestCase):
    def setUp(self):
        self.memory = {
            "schema": "zoeos.safe-step-learning-memory.v1",
            "memory_id": "fixture",
            "entries": [
                {"sequence": 1, "result": "failure", "evidence_id": "old",
                 "finding": "Failed attempt retained.", "learning_rules": ["Keep failures."]}
            ],
        }
        self.evidence = {
            "result": "success", "evidence_id": "new",
            "finding": "Corrected candidate passed.",
            "learning_rules": ["Verify exact bytes before admission."],
        }
        self.receipt = build_candidate_update(self.memory, self.evidence)
        self.receipt_pins = {
            "expected_memory_fingerprint_sha256": self.receipt["input_memory_fingerprint_sha256"],
            "expected_receipt_fingerprint_sha256": self.receipt["fingerprint_sha256"],
        }
        self.verification = verify_candidate_update(
            self.memory, self.evidence, self.receipt, **self.receipt_pins
        )
        self.pins = {
            **self.receipt_pins,
            "expected_verification_fingerprint_sha256": self.verification["fingerprint_sha256"],
        }

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec(MODULE), "learning admission gate is not implemented")
        return importlib.import_module(MODULE)

    def admit(self, **overrides):
        args = {
            "memory": self.memory,
            "evidence": self.evidence,
            "receipt": self.receipt,
            "verification": self.verification,
            **self.pins,
            **overrides,
        }
        return self.module().build_admission_candidate(**args)

    def reject(self, pattern, **overrides):
        with self.assertRaisesRegex(self.module().LearningAdmissionError, pattern):
            self.admit(**overrides)

    def request(self):
        return {
            "memory": self.memory,
            "evidence": self.evidence,
            "receipt": self.receipt,
            "verification": self.verification,
        }

    def cli(self, raw):
        self.module()
        return subprocess.run(
            [sys.executable, "-m", MODULE,
             "--expected-memory-sha256", self.pins["expected_memory_fingerprint_sha256"],
             "--expected-receipt-sha256", self.pins["expected_receipt_fingerprint_sha256"],
             "--expected-verification-sha256", self.pins["expected_verification_fingerprint_sha256"]],
            input=raw, capture_output=True, cwd=ROOT, timeout=10,
            env={"PATH": os.defpath, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_verified_success_becomes_review_only_admission_candidate(self):
        result = self.admit()
        self.assertEqual(result, self.admit())
        self.assertEqual(result["status"], "ready_for_explicit_persistence_review")
        self.assertEqual(result["candidate_memory"], self.receipt["candidate_memory"])
        self.assertEqual(result["candidate_memory_fingerprint_sha256"],
                         self.receipt["candidate_memory_fingerprint_sha256"])
        self.assertEqual(result["learning_hook"]["next_safe_action"],
                         "review_candidate_memory_before_external_persistence")
        self.assertTrue(all(value is False for value in result["authority"].values()))
        body = {k: v for k, v in result.items() if k != "fingerprint_sha256"}
        self.assertEqual(result["fingerprint_sha256"], hashlib.sha256(canonical(body)).hexdigest())

    def test_inputs_are_not_mutated(self):
        before = deepcopy(self.request())
        self.admit()
        self.assertEqual(before, self.request())

    def test_verification_report_is_reconstructed_not_trusted(self):
        report = deepcopy(self.verification)
        report["status"] = "approved"
        self.reject("verification_report_mismatch", verification=report)

    def test_rehashing_forged_verification_does_not_bypass_independent_pin(self):
        report = deepcopy(self.verification)
        report["authority"]["may_persist_memory"] = True
        body = {k: v for k, v in report.items() if k != "fingerprint_sha256"}
        report["fingerprint_sha256"] = hashlib.sha256(canonical(body)).hexdigest()
        self.reject("verification_anchor_mismatch", verification=report,
                    expected_verification_fingerprint_sha256=report["fingerprint_sha256"])

    def test_wrong_or_malformed_verification_pin_is_rejected(self):
        for value in [None, True, 1, "", "a" * 63, "A" * 64, "0" * 64]:
            with self.subTest(value=value):
                self.reject("verification_anchor", expected_verification_fingerprint_sha256=value)

    def test_memory_drift_is_rejected_by_underlying_receipt_verifier(self):
        memory = deepcopy(self.memory)
        memory["entries"][0]["finding"] = "Changed current memory."
        self.reject("receipt_verification_failed:memory_anchor_mismatch", memory=memory)

    def test_receipt_tampering_is_rejected_by_underlying_receipt_verifier(self):
        receipt = deepcopy(self.receipt)
        receipt["candidate_memory"]["entries"][-1]["result"] = "failure"
        self.reject("receipt_verification_failed:receipt_mismatch", receipt=receipt)

    def test_failure_evidence_remains_failure_and_blocks_next_step(self):
        evidence = {**self.evidence, "result": "failure", "evidence_id": "failed-new"}
        receipt = build_candidate_update(self.memory, evidence)
        receipt_pins = {
            "expected_memory_fingerprint_sha256": receipt["input_memory_fingerprint_sha256"],
            "expected_receipt_fingerprint_sha256": receipt["fingerprint_sha256"],
        }
        verification = verify_candidate_update(self.memory, evidence, receipt, **receipt_pins)
        result = self.admit(
            evidence=evidence,
            receipt=receipt,
            verification=verification,
            **receipt_pins,
            expected_verification_fingerprint_sha256=verification["fingerprint_sha256"],
        )
        self.assertEqual(result["status"], "failure_evidence_ready_for_explicit_persistence_review")
        self.assertEqual(result["candidate_memory"]["entries"][-1]["result"], "failure")
        self.assertEqual(result["learning_hook"]["next_safe_action"],
                         "review_and_persist_failure_evidence_then_halt_next_step")

    def test_candidate_memory_fingerprint_is_recomputed(self):
        result = self.admit()
        expected = hashlib.sha256(canonical(result["candidate_memory"])).hexdigest()
        self.assertEqual(result["candidate_memory_fingerprint_sha256"], expected)

    def test_admission_packet_contains_verifier_fingerprint_and_scope(self):
        result = self.admit()
        self.assertEqual(result["verification_fingerprint_sha256"],
                         self.verification["fingerprint_sha256"])
        self.assertEqual(result["scope"], "verified_learning_transition_admission_not_persistence")

    def test_cli_success_is_clean_json(self):
        run = self.cli(canonical(self.request()))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), self.admit())
        self.assertEqual(run.stderr, b"")

    def test_cli_tamper_returns_blocked_json(self):
        request = deepcopy(self.request())
        request["receipt"]["authority"]["may_merge"] = True
        run = self.cli(canonical(request))
        self.assertEqual(run.returncode, 2)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["learning_hook"]["next_safe_action"],
                         "retain_rejection_and_review_learning_handoff")
        self.assertTrue(all(value is False for value in result["authority"].values()))
        self.assertEqual(run.stderr, b"")

    def test_cli_rejects_unknown_request_fields(self):
        request = {**self.request(), "hidden": True}
        run = self.cli(canonical(request))
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "request_fields_invalid")

    def test_cli_rejects_duplicate_json_keys(self):
        raw = canonical(self.request()).replace(
            b'"verification":{', b'"verification":{},"verification":{', 1
        )
        run = self.cli(raw)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "duplicate_json_key")

    def test_cli_rejects_nonfinite_numbers(self):
        raw = canonical(self.request()).replace(b'"sequence":1', b'"sequence":NaN', 1)
        run = self.cli(raw)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "nonfinite_json_number")

    def test_cli_rejects_malformed_shapes_and_utf8(self):
        for raw in [b"{", b"\xff", b"[]", b"{}", b"null"]:
            with self.subTest(raw=raw):
                run = self.cli(raw)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(json.loads(run.stdout)["status"], "blocked")
                self.assertEqual(run.stderr, b"")

    def test_api_and_cli_reject_oversized_payloads(self):
        huge = deepcopy(self.verification)
        huge["padding"] = "x" * (2 * 1024 * 1024)
        self.reject("payload_too_large", verification=huge)
        run = self.cli(b" " * (2 * 1024 * 1024 + 1))
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "payload_too_large")

    def test_boolean_or_numeric_verification_fields_cannot_alias_expected_json(self):
        report = deepcopy(self.verification)
        report["authority"]["may_merge"] = 0
        self.reject("verification_report_mismatch", verification=report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
