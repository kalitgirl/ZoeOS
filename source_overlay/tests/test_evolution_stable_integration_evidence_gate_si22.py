"""Fail-closed tests for si22's host-pinned, non-authorizing readiness gate."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from skills.evolution.stable_integration_evidence_gate import (
    EVIDENCE_SCHEMA, StableIntegrationEvidenceError, canonical_bytes, digest,
    review_pinned_integration_evidence,
)

CHILD = "a" * 64
PARENT = "b" * 64
NOW = "2026-10-24T08:02:00Z"
OBSERVED = "2026-10-24T08:01:00Z"
REPOSITORY = "kalitgirl/ZoeOS"
GATES = (
    "source_review", "checkout_clean", "python_regressions",
    "integration_tests", "application_smoke", "xcode_build", "remote_ci",
)


def evidence(default="not_run"):
    return {
        "schema": EVIDENCE_SCHEMA,
        "candidate_sha256": CHILD,
        "parent_sha256": PARENT,
        "repository": REPOSITORY,
        "observed_at_utc": OBSERVED,
        "gates": {name: default for name in GATES},
    }


class IntegrationEvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.payload = evidence()
        self.inspector = patch(
            "skills.evolution.stable_integration_evidence_gate.inspect_pinned_candidate",
            return_value={
                "candidate_version": "0.94.0-p17-si22",
                "parent_version": "0.94.0-p17-si21",
                "report_fingerprint_sha256": "c" * 64,
            },
        )
        self.mock_inspect = self.inspector.start()
        self.addCleanup(self.inspector.stop)

    def review(self, payload=None, **kwargs):
        value = self.payload if payload is None else payload
        parameters = {
            "expected_candidate_sha256": CHILD,
            "parent_path": Path("/tmp/parent-test.zip"),
            "expected_parent_sha256": PARENT,
            "host_evidence": value,
            "independently_expected_evidence_sha256": digest(value),
            "expected_repository": REPOSITORY,
            "host_now_utc": NOW,
        }
        parameters.update(kwargs)
        return review_pinned_integration_evidence(Path("/tmp/child-test.zip"), **parameters)

    def assert_rejected(self, payload=None, *, reason=None, **kwargs):
        with self.assertRaises(StableIntegrationEvidenceError) as raised:
            self.review(payload, **kwargs)
        if reason is not None:
            self.assertIn(reason, str(raised.exception))
        self.mock_inspect.assert_not_called()

    def test_missing_validation_is_blocking_not_success(self):
        report = self.review()
        self.assertEqual(report["state"], "blocked_incomplete_validation")
        self.assertEqual(report["not_run_gates"], list(GATES))
        self.assertFalse(report["production_integrated"])

    def test_failed_check_blocks_even_if_six_pass(self):
        self.payload = evidence("pass")
        self.payload["gates"]["xcode_build"] = "fail"
        report = self.review()
        self.assertEqual(report["state"], "blocked_failed_validation")
        self.assertEqual(report["failed_gates"], ["xcode_build"])
        self.assertEqual(report["learning_hook"]["reason_codes"], ["validation_failed_xcode_build"])

    def test_failures_take_precedence_over_not_run(self):
        self.payload["gates"]["remote_ci"] = "fail"
        report = self.review()
        self.assertEqual(report["state"], "blocked_failed_validation")
        self.assertEqual(report["failed_gates"], ["remote_ci"])
        self.assertEqual(report["not_run_gates"], list(GATES[:-1]))

    def test_all_pass_only_requests_owner_review(self):
        self.payload = evidence("pass")
        report = self.review()
        self.assertEqual(report["state"], "ready_for_explicit_owner_review_only")
        self.assertEqual(report["next_safe_step"], "obtain_fresh_ref_check_and_owner_approval")
        self.assertTrue(report["owner_approval_required"])
        self.assertFalse(report["production_integrated"])
        self.assertEqual(report["failed_gates"], [])
        self.assertEqual(report["not_run_gates"], [])
        self.assertTrue(all(value is False for value in report["authority"].values()))

    def test_exactly_ten_false_permissions(self):
        self.assertEqual(len(self.review()["authority"]), 10)
        self.assertNotIn("commands", self.review())

    def test_deterministic_fingerprint_bound_to_report(self):
        first = self.review()
        second = self.review()
        self.assertEqual(first, second)
        receipt = dict(first)
        claimed = receipt.pop("report_fingerprint_sha256")
        self.assertEqual(claimed, digest(receipt))

    def test_tampered_host_evidence_cannot_match_independent_pin(self):
        original_pin = digest(self.payload)
        self.payload["gates"]["xcode_build"] = "pass"
        self.assert_rejected(reason="pin_mismatch", independently_expected_evidence_sha256=original_pin)

    def test_wrong_child_binding(self):
        self.payload["candidate_sha256"] = "c" * 64
        self.assert_rejected(reason="artifact_binding_mismatch")

    def test_wrong_parent_binding(self):
        self.payload["parent_sha256"] = "c" * 64
        self.assert_rejected(reason="artifact_binding_mismatch")

    def test_wrong_repository(self):
        self.payload["repository"] = "someone/OtherRepo"
        self.assert_rejected(reason="repository_mismatch")

    def test_missing_field(self):
        del self.payload["repository"]
        self.assert_rejected(reason="fields_invalid")

    def test_extra_field(self):
        self.payload["authorized"] = True
        self.assert_rejected(reason="fields_invalid")

    def test_wrong_schema(self):
        self.payload["schema"] = "zoeos.host-app-validation-evidence.v999"
        self.assert_rejected(reason="schema_invalid")

    def test_gate_set_missing_field(self):
        del self.payload["gates"]["remote_ci"]
        self.assert_rejected(reason="gate_set_invalid")

    def test_gate_set_extra_permission(self):
        self.payload["gates"]["may_promote"] = "pass"
        self.assert_rejected(reason="gate_set_invalid")

    def test_boolean_pass_is_rejected(self):
        self.payload["gates"]["python_regressions"] = True
        self.assert_rejected(reason="gate_state_invalid")

    def test_uppercase_pass_is_rejected(self):
        self.payload["gates"]["python_regressions"] = "PASS"
        self.assert_rejected(reason="gate_state_invalid")

    def test_arbitrary_shell_command_is_not_a_gate_result(self):
        self.payload["gates"]["xcode_build"] = "$(rm -rf /)"
        self.assert_rejected(reason="gate_state_invalid")

    def test_future_observation_is_rejected(self):
        self.payload["observed_at_utc"] = "2026-10-24T08:03:00Z"
        self.assert_rejected(reason="observation_stale_or_future")

    def test_stale_observation_is_rejected(self):
        self.payload["observed_at_utc"] = "2026-10-24T07:56:59Z"
        self.assert_rejected(reason="observation_stale_or_future")

    def test_five_minute_boundary_allowed(self):
        self.payload["observed_at_utc"] = "2026-10-24T07:57:00Z"
        self.assertEqual(self.review()["state"], "blocked_incomplete_validation")

    def test_invalid_timestamp_rejected(self):
        self.payload["observed_at_utc"] = "2026-02-30T08:00:00Z"
        self.assert_rejected(reason="timestamp_invalid")

    def test_wrong_timezone_rejected(self):
        self.payload["observed_at_utc"] = "2026-10-24T09:00:00+01:00"
        self.assert_rejected(reason="timestamp_invalid")

    def test_wrong_clock_rejected(self):
        self.assert_rejected(reason="timestamp_invalid", host_now_utc="soon")

    def test_uppercase_pin_rejected(self):
        self.assert_rejected(reason="candidate_pin_invalid", expected_candidate_sha256="A" * 64)

    def test_wrong_host_pin_rejected(self):
        self.assert_rejected(reason="evidence_pin_mismatch",
                             independently_expected_evidence_sha256="d" * 64)

    def test_bad_repository_parameter_rejected(self):
        self.assert_rejected(reason="repository_invalid", expected_repository="../ZoeOS")

    def test_host_evidence_must_be_builtin_dict(self):
        class DictLike(dict):
            pass
        payload = DictLike(self.payload)
        with self.assertRaises(StableIntegrationEvidenceError):
            self.review(payload)
        self.mock_inspect.assert_not_called()

    def test_nonfinite_host_evidence_rejected(self):
        self.payload["gates"]["xcode_build"] = float("nan")
        with self.assertRaises(StableIntegrationEvidenceError):
            self.review()
        self.mock_inspect.assert_not_called()

    def test_oversize_host_evidence_rejected(self):
        self.payload["extra"] = "X" * 10000
        with self.assertRaises(StableIntegrationEvidenceError):
            self.review()
        self.mock_inspect.assert_not_called()

    def test_inspector_failure_is_not_bypassed(self):
        from skills.evolution.stable_candidate_pinned_preflight import StablePinnedPreflightError
        self.mock_inspect.side_effect = StablePinnedPreflightError("pinned_preflight_host_digest_pin_mismatch")
        with self.assertRaises(StablePinnedPreflightError):
            self.review()

    def test_inspector_receives_expected_pins(self):
        self.review()
        kwargs = self.mock_inspect.call_args.kwargs
        self.assertEqual(kwargs["expected_candidate_sha256"], CHILD)
        self.assertEqual(kwargs["expected_parent_sha256"], PARENT)

    def test_unchanged_evidence_input(self):
        before = deepcopy(self.payload)
        self.review()
        self.assertEqual(self.payload, before)

    def test_fingerprint_changes_with_a_gate(self):
        first = self.review()["report_fingerprint_sha256"]
        self.payload["gates"]["python_regressions"] = "pass"
        second = self.review()["report_fingerprint_sha256"]
        self.assertNotEqual(first, second)

    def test_learning_hook_never_claims_write(self):
        out = self.review()
        self.assertEqual(out["learning_hook"]["state"], "proposed_observation_not_written")
        self.assertFalse(out["authority"]["may_write_learning"])


if __name__ == "__main__":
    unittest.main()
