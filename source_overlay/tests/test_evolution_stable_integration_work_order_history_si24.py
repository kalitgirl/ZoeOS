"""si24: history provenance and consecutive retry rules, stdlib unittest."""
import copy
import hashlib
import json
import unittest

from skills.evolution.stable_integration_work_order import _digest, prepare_integration_work_order, VERSION
from test_evolution_stable_integration_work_order_si23 import (
    CHILD, GATES, HEAD, REPO, TIME, make_review,
)


def event(gate, outcome, identity):
    return {"gate": gate, "outcome": outcome, "attempt_id": identity}


class AttemptHistorySemanticsTests(unittest.TestCase):
    def setUp(self):
        self.review = make_review({g: ("fail" if g == "xcode_build" else "pass") for g in GATES})

    def run_plan(self, attempts):
        return prepare_integration_work_order(
            pinned_review=self.review,
            independently_expected_report_sha256=_digest(self.review),
            expected_candidate_sha256=CHILD,
            expected_repository=REPO,
            observed_branch_ref="refs/heads/zoeos-reviewed-candidate",
            observed_commit_sha1=HEAD,
            host_observed_at_utc=TIME,
            host_now_utc="2026-10-25T09:03:00Z",
            recent_attempts=attempts,
        )

    def test_component_version_upgraded(self):
        self.assertEqual(VERSION, "0.2.0")

    def test_three_consecutive_failures_escalate(self):
        attempts = [event("xcode_build", "fail", str(i)) for i in range(3)]
        report = self.run_plan(attempts)
        self.assertEqual(report["action"], "stop_repeated_failures_request_owner_review")
        self.assertEqual(report["recorded_failures_for_target"], 3)
        self.assertEqual(report["consecutive_failures_for_target"], 3)

    def test_success_resets_retry_streak(self):
        attempts = [event("xcode_build", "fail", "a"), event("xcode_build", "fail", "b"),
                    event("xcode_build", "pass", "c"), event("xcode_build", "fail", "d")]
        report = self.run_plan(attempts)
        self.assertEqual(report["recorded_failures_for_target"], 3)
        self.assertEqual(report["consecutive_failures_for_target"], 1)
        self.assertEqual(report["action"], "inspect_failed_gate_with_trusted_host")

    def test_other_gate_success_does_not_clear_target_failure_streak(self):
        attempts = [event("xcode_build", "fail", "a"),
                    event("application_smoke", "pass", "b"),
                    event("xcode_build", "fail", "c"),
                    event("remote_ci", "pass", "d"),
                    event("xcode_build", "fail", "e")]
        report = self.run_plan(attempts)
        self.assertEqual(report["consecutive_failures_for_target"], 3)
        self.assertEqual(report["action"], "stop_repeated_failures_request_owner_review")

    def test_other_gate_failures_do_not_increase_target_streak(self):
        attempts = [event("xcode_build", "fail", "a"),
                    event("remote_ci", "fail", "b"),
                    event("xcode_build", "fail", "c")]
        report = self.run_plan(attempts)
        self.assertEqual(report["consecutive_failures_for_target"], 2)
        self.assertEqual(report["action"], "inspect_failed_gate_with_trusted_host")

    def test_success_after_three_failures_ends_escalation(self):
        attempts = [event("xcode_build", "fail", str(i)) for i in range(3)] + [event("xcode_build", "pass", "reset")]
        report = self.run_plan(attempts)
        self.assertEqual(report["consecutive_failures_for_target"], 0)
        self.assertEqual(report["recorded_failures_for_target"], 3)
        self.assertEqual(report["action"], "inspect_failed_gate_with_trusted_host")

    def test_failure_run_after_reset_restarts_correctly(self):
        attempts = [event("xcode_build", "fail", "a"), event("xcode_build", "fail", "b"),
                    event("xcode_build", "pass", "c"), event("xcode_build", "fail", "d"),
                    event("xcode_build", "fail", "e"), event("xcode_build", "fail", "f")]
        self.assertEqual(self.run_plan(attempts)["consecutive_failures_for_target"], 3)
        self.assertEqual(self.run_plan(attempts)["action"], "stop_repeated_failures_request_owner_review")

    def test_ordered_history_digest_matches_exact_json(self):
        attempts = [event("xcode_build", "pass", "p"), event("xcode_build", "fail", "f")]
        result = self.run_plan(attempts)
        self.assertEqual(result["ordered_attempt_history_sha256"], _digest(attempts))

    def test_different_histories_same_counts_now_different_report_fingerprints(self):
        a = [event("xcode_build", "fail", "alpha"), event("xcode_build", "fail", "beta")]
        b = [event("xcode_build", "fail", "beta"), event("xcode_build", "fail", "alpha")]
        first, second = self.run_plan(a), self.run_plan(b)
        self.assertEqual(first["recorded_failures_for_target"], second["recorded_failures_for_target"])
        self.assertEqual(first["consecutive_failures_for_target"], second["consecutive_failures_for_target"])
        self.assertNotEqual(first["work_order_fingerprint_sha256"], second["work_order_fingerprint_sha256"])

    def test_reordering_reset_history_changes_streak_and_digest(self):
        a = [event("xcode_build", "pass", "ok"), event("xcode_build", "fail", "bad")]
        b = list(reversed(a))
        first, second = self.run_plan(a), self.run_plan(b)
        self.assertEqual(first["consecutive_failures_for_target"], 1)
        self.assertEqual(second["consecutive_failures_for_target"], 0)
        self.assertNotEqual(first["ordered_attempt_history_sha256"], second["ordered_attempt_history_sha256"])

    def test_unique_ids_even_when_same_outcome(self):
        with self.assertRaisesRegex(ValueError, "history_replay"):
            self.run_plan([event("xcode_build", "fail", "x"), event("xcode_build", "fail", "x")])

    def test_malformed_history_not_fingerprinted_and_rejected(self):
        with self.assertRaisesRegex(ValueError, "history_entry_invalid"):
            self.run_plan([dict(event("xcode_build", "fail", "a"), command="git push")])

    def test_history_immutable(self):
        a = [event("xcode_build", "fail", "a"), event("xcode_build", "pass", "b")]
        original = copy.deepcopy(a)
        self.run_plan(a)
        self.assertEqual(a, original)

    def test_empty_history_has_fixed_digest_and_no_streak(self):
        report = self.run_plan([])
        self.assertEqual(report["ordered_attempt_history_sha256"], hashlib.sha256(b"[]").hexdigest())
        self.assertEqual(report["consecutive_failures_for_target"], 0)

    def test_no_target_still_fingerprints_evidence_without_promotion(self):
        self.review = make_review({g: "pass" for g in GATES})
        report = self.run_plan([event("xcode_build", "fail", "f")])
        self.assertIsNone(report["target_gate"])
        self.assertEqual(report["consecutive_failures_for_target"], 0)
        self.assertFalse(report["production_integrated"])
        self.assertTrue(report["owner_approval_required"])

    def test_changed_attempt_id_changes_commitment(self):
        a = self.run_plan([event("xcode_build", "fail", "a")])
        b = self.run_plan([event("xcode_build", "fail", "b")])
        self.assertNotEqual(a["ordered_attempt_history_sha256"], b["ordered_attempt_history_sha256"])

    def test_history_max_entries_boundary(self):
        attempts = [event("xcode_build", "fail", str(i)) for i in range(16)]
        self.assertEqual(self.run_plan(attempts)["recent_attempt_count"], 16)
        with self.assertRaisesRegex(ValueError, "history_invalid"):
            self.run_plan(attempts + [event("xcode_build", "fail", "extra")])

    def test_provenance_and_memory_permissions_remain_strict(self):
        out = self.run_plan([event("xcode_build", "fail", "x")])
        self.assertFalse(out["learning_hook"]["attempt_history_is_authenticated_by_this_component"])
        self.assertTrue(out["learning_hook"]["no_memory_write"])
        self.assertTrue(out["learning_hook"]["retry_limit_uses_consecutive_failure_streak"])
        self.assertFalse(any(out["authority"].values()))

    def test_final_output_digest_covers_new_fields(self):
        out = self.run_plan([event("xcode_build", "fail", "a")])
        body = dict(out)
        claimed = body.pop("work_order_fingerprint_sha256")
        self.assertEqual(claimed, _digest(body))

    def test_deterministic_output(self):
        attempts = [event("xcode_build", "fail", "a")]
        self.assertEqual(self.run_plan(attempts), self.run_plan(attempts))


if __name__ == "__main__":
    unittest.main()
