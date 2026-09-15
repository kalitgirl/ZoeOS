"""Regression tests for the review-only p4 receipt verification boundary."""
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

MODULE = "zoeos_integration.safe_step_evidence_receipt_verifier"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class EvidenceReceiptVerifierTests(unittest.TestCase):
    def setUp(self):
        self.memory = {
            "schema": "zoeos.safe-step-learning-memory.v1", "memory_id": "fixture",
            "entries": [{"sequence": 1, "result": "failure", "evidence_id": "old",
                         "finding": "Failed attempt retained.", "learning_rules": []}],
        }
        self.evidence = {"result": "success", "evidence_id": "new",
                         "finding": "Corrected candidate passed.", "learning_rules": ["Verify exact bytes."]}
        self.receipt = build_candidate_update(self.memory, self.evidence)
        self.pins = {
            "expected_memory_fingerprint_sha256": self.receipt["input_memory_fingerprint_sha256"],
            "expected_receipt_fingerprint_sha256": self.receipt["fingerprint_sha256"],
        }

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec(MODULE), "receipt verifier is not implemented")
        return importlib.import_module(MODULE)

    def verify(self, **overrides):
        args = {"memory": self.memory, "evidence": self.evidence,
                "receipt": self.receipt, **self.pins, **overrides}
        return self.module().verify_candidate_update(**args)

    def reject(self, pattern, **overrides):
        with self.assertRaisesRegex(self.module().EvidenceReceiptVerificationError, pattern):
            self.verify(**overrides)

    def cli(self, data):
        self.module()
        return subprocess.run(
            [sys.executable, "-m", MODULE, "--expected-memory-sha256",
             self.pins["expected_memory_fingerprint_sha256"], "--expected-receipt-sha256",
             self.pins["expected_receipt_fingerprint_sha256"]],
            input=data, capture_output=True, cwd=ROOT, timeout=10,
            env={"PATH": os.defpath, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def request(self):
        return {"memory": self.memory, "evidence": self.evidence, "receipt": self.receipt}

    def test_valid_success_is_verified_and_deterministic(self):
        result = self.verify()
        self.assertEqual(result, self.verify())
        self.assertEqual(result["status"], "verified_candidate_transition")
        self.assertEqual(result["scope"], "receipt_integrity_not_build_attestation")
        self.assertTrue(all(v is False for v in result["authority"].values()))
        body = {k: v for k, v in result.items() if k != "fingerprint_sha256"}
        self.assertEqual(result["fingerprint_sha256"], hashlib.sha256(canonical(body)).hexdigest())

    def test_inputs_are_not_mutated(self):
        before = deepcopy(self.request())
        self.verify()
        self.assertEqual(before, self.request())

    def test_failure_is_verified_but_never_changed_to_success(self):
        evidence = {**self.evidence, "result": "failure"}
        receipt = build_candidate_update(self.memory, evidence)
        result = self.verify(evidence=evidence, receipt=receipt,
                             expected_receipt_fingerprint_sha256=receipt["fingerprint_sha256"])
        self.assertEqual(result["appended_evidence"]["result"], "failure")
        self.assertEqual(result["learning_hook"]["next_safe_action"], "review_failed_build_evidence_before_next_step")

    def test_stale_memory_anchor_is_rejected(self):
        memory = deepcopy(self.memory)
        memory["entries"][0]["finding"] = "Different retained memory."
        self.reject("memory_anchor_mismatch", memory=memory)

    def test_different_evidence_is_not_covered_by_original_receipt_anchor(self):
        self.reject("receipt_anchor_mismatch", evidence={**self.evidence, "finding": "Different evidence."})

    def test_missing_or_malformed_anchors_are_rejected(self):
        for key in self.pins:
            for value in [None, True, 123, "", "a" * 63, "G" * 64, "A" * 64]:
                with self.subTest(key=key, value=value):
                    self.reject("anchor_invalid", **{key: value})

    def test_wrong_well_formed_anchors_are_rejected(self):
        for key in self.pins:
            with self.subTest(key=key):
                self.reject("anchor_mismatch", **{key: "0" * 64})

    def test_receipt_tampering_is_rejected(self):
        mutations = [
            lambda r: r.update(status="approved"),
            lambda r: r["candidate_memory"]["entries"][0].update(finding="History rewritten."),
            lambda r: r["appended_evidence"].update(sequence=99),
            lambda r: r["authority"].update(may_execute_commands=True),
            lambda r: r["authority"].update(may_persist_memory=True),
            lambda r: r["learning_hook"].update(next_safe_action="promote_now"),
            lambda r: r.update(extra="not in recorder output"),
            lambda r: r.pop("fingerprint_sha256"),
            lambda r: r.update(candidate_memory_fingerprint_sha256="0" * 64),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                receipt = deepcopy(self.receipt)
                mutate(receipt)
                self.reject("receipt_mismatch", receipt=receipt)

    def test_rehashing_a_forged_receipt_does_not_make_it_valid(self):
        receipt = deepcopy(self.receipt)
        receipt["candidate_memory"]["entries"][0]["result"] = "success"
        receipt["fingerprint_sha256"] = hashlib.sha256(canonical(
            {k: v for k, v in receipt.items() if k != "fingerprint_sha256"})).hexdigest()
        self.reject("receipt_mismatch", receipt=receipt)

    def test_numeric_false_is_not_a_boolean_authority_flag(self):
        receipt = deepcopy(self.receipt)
        receipt["authority"]["may_execute_commands"] = 0
        self.reject("receipt_mismatch", receipt=receipt)

    def test_boolean_and_float_sequences_are_not_integers(self):
        for value in [True, 1.0, "1"]:
            memory = deepcopy(self.memory)
            memory["entries"][0]["sequence"] = value
            self.reject("sequence_type_invalid", memory=memory)

    def test_coercible_nonstring_evidence_is_rejected(self):
        for key in ["result", "evidence_id", "finding"]:
            self.reject("text_type_invalid", evidence={**self.evidence, key: 123})
        self.reject("rules_type_invalid", evidence={**self.evidence, "learning_rules": [123]})

    def test_unknown_input_fields_are_not_silently_discarded(self):
        self.reject("fields_invalid", memory={**self.memory, "hidden_authority": True})
        self.reject("fields_invalid", evidence={**self.evidence, "sequence": 2})

    def test_existing_recorder_rejections_are_preserved(self):
        self.reject("recorder_rejected", evidence={**self.evidence, "evidence_id": "old"})
        memory = deepcopy(self.memory)
        memory["entries"][0]["sequence"] = 2
        self.reject("recorder_rejected", memory=memory)

    def test_oversized_api_payload_is_rejected(self):
        self.reject("payload_too_large", receipt={"padding": "x" * (2 * 1024 * 1024)})

    def test_cli_success_has_no_traceback(self):
        run = self.cli(canonical(self.request()))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), self.verify())
        self.assertEqual(run.stderr, b"")

    def test_cli_tamper_returns_blocked_json_and_nonzero_exit(self):
        self.receipt["authority"]["may_merge"] = True
        run = self.cli(canonical(self.request()))
        self.assertEqual(run.returncode, 2)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(all(v is False for v in result["authority"].values()))
        self.assertEqual(result["learning_hook"]["next_safe_action"], "retain_rejection_and_review_inputs")
        self.assertEqual(run.stderr, b"")

    def test_duplicate_json_keys_are_rejected(self):
        raw = canonical(self.request()).replace(b'"may_merge":false', b'"may_merge":true,"may_merge":false')
        run = self.cli(raw)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "duplicate_json_key")

    def test_nonfinite_json_numbers_are_rejected(self):
        raw = canonical(self.request()).replace(b'"sequence":1', b'"sequence":NaN')
        run = self.cli(raw)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "nonfinite_json_number")

    def test_malformed_json_utf8_and_request_shapes_are_rejected(self):
        for raw in [b"{", b"\xff", b"[]", b"{}", b"null"]:
            with self.subTest(raw=raw):
                run = self.cli(raw)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(json.loads(run.stdout)["status"], "blocked")
                self.assertEqual(run.stderr, b"")

    def test_oversized_cli_input_is_rejected(self):
        run = self.cli(b" " * (2 * 1024 * 1024 + 1))
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["reason"], "payload_too_large")

    def test_supported_p4_normalization_remains_deterministic(self):
        evidence = {**self.evidence, "finding": "  Valid finding.  ", "learning_rules": ["Same.", "Same."]}
        receipt = build_candidate_update(self.memory, evidence)
        result = self.verify(evidence=evidence, receipt=receipt,
                             expected_receipt_fingerprint_sha256=receipt["fingerprint_sha256"])
        self.assertEqual(result["appended_evidence"]["learning_rules"], ["Same."])


if __name__ == "__main__":
    unittest.main(verbosity=2)
