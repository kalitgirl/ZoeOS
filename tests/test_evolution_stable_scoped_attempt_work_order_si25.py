"""si25: independent host pins and candidate-specific retry-history isolation."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import unittest

from skills.evolution.stable_integration_work_order import _digest
from skills.evolution.stable_scoped_attempt_work_order import (
    SCHEMA, VERSION, StableScopedAttemptWorkOrderError,
    prepare_scoped_integration_work_order, scoped_attempt_history_digest,
)
from test_evolution_stable_integration_work_order_si23 import (
    CHILD, HEAD, REPO, TIME, GATES, make_review,
)

BRANCH = "refs/heads/evolution-p17-si25-scoped-retry"


def event(i, outcome="fail", gate="xcode_build", **extra):
    row = {
        "attempt_id": "host_" + str(i),
        "recorded_at_utc": f"2026-10-25T08:59:{i:02d}Z",
        "repository": REPO,
        "ref": BRANCH,
        "commit_sha1": HEAD,
        "candidate_sha256": CHILD,
        "gate": gate,
        "outcome": outcome,
    }
    row.update(extra)
    return row


class ScopedAttemptTests(unittest.TestCase):
    def setUp(self):
        self.review = make_review({gate: "fail" if gate == "xcode_build" else "pass" for gate in GATES})
        self.history = [event(1), event(2), event(3)]

    def plan(self, history=None, **overrides):
        history = self.history if history is None else history
        args = {
            "pinned_review": self.review,
            "independently_expected_report_sha256": _digest(self.review),
            "expected_candidate_sha256": CHILD,
            "expected_repository": REPO,
            "observed_branch_ref": BRANCH,
            "observed_commit_sha1": HEAD,
            "host_observed_at_utc": TIME,
            "host_now_utc": "2026-10-25T09:03:00Z",
            "scoped_recent_attempts": history,
            "independently_expected_attempts_sha256": scoped_attempt_history_digest(history),
        }
        args.update(overrides)
        return prepare_scoped_integration_work_order(**args)

    def rejects(self, reason, history=None, **overrides):
        with self.assertRaisesRegex(StableScopedAttemptWorkOrderError, "scoped_attempt_work_order_" + reason):
            self.plan(history, **overrides)

    def test_version_and_schema(self):
        plan = self.plan()
        self.assertEqual(plan["schema"], SCHEMA)
        self.assertEqual(plan["component_version"], VERSION)

    def test_three_scoped_failures_escalate_without_permissions(self):
        out = self.plan()
        self.assertEqual(out["action"], "stop_repeated_failures_request_owner_review")
        self.assertEqual(out["consecutive_failures_for_target"], 3)
        self.assertTrue(all(value is False for value in out["authority"].values()))
        self.assertTrue(out["owner_approval_required"])
        self.assertFalse(out["production_integrated"])

    def test_scoped_reset_same_gate(self):
        out = self.plan([event(1), event(2, "pass"), event(3)])
        self.assertEqual(out["consecutive_failures_for_target"], 1)
        self.assertEqual(out["recorded_failures_for_target"], 2)
        self.assertEqual(out["action"], "inspect_failed_gate_with_trusted_host")

    def test_other_gate_success_does_not_reset_target(self):
        out = self.plan([event(1), event(2, "pass", "remote_ci"), event(3)])
        self.assertEqual(out["consecutive_failures_for_target"], 2)

    def test_reject_candidate_history_from_prior_build(self):
        self.rejects("receipt_scope_mismatch_candidate_sha256", [event(1, candidate_sha256="d" * 64)])

    def test_reject_commit_history_from_another_build(self):
        self.rejects("receipt_scope_mismatch_commit_sha1", [event(1, commit_sha1="d" * 40)])

    def test_reject_repository_alias(self):
        self.rejects("receipt_scope_mismatch_repository", [event(1, repository="Someone/ZoeOS")])

    def test_reject_other_branch(self):
        self.rejects("receipt_scope_mismatch_ref", [event(1, ref="refs/heads/other")])

    def test_independent_history_pin_is_required(self):
        for value in (None, True, "A" * 64, "f" * 63, "invalid"):
            with self.subTest(value=value):
                self.rejects("history_pin_invalid", independently_expected_attempts_sha256=value)

    def test_tampered_history_cannot_match_stored_host_pin(self):
        old = scoped_attempt_history_digest(self.history)
        changed = deepcopy(self.history)
        changed[0]["outcome"] = "pass"
        self.rejects("history_pin_mismatch", changed, independently_expected_attempts_sha256=old)

    def test_different_id_cannot_match_stored_host_pin(self):
        original = scoped_attempt_history_digest(self.history)
        tampered = deepcopy(self.history)
        tampered[0]["attempt_id"] = "forged"
        self.rejects("history_pin_mismatch", tampered, independently_expected_attempts_sha256=original)

    def test_out_of_order_host_receipts_rejected(self):
        self.rejects("receipt_not_strictly_chronological", [event(2), event(1)])

    def test_duplicate_second_timestamp_rejected(self):
        self.rejects("receipt_not_strictly_chronological", [event(1), event(2, recorded_at_utc=event(1)["recorded_at_utc"])])

    def test_future_test_receipt_rejected(self):
        self.rejects("receipt_after_head_observation", [event(1, recorded_at_utc="2026-10-25T09:00:01Z")])

    def test_duplicate_attempt_id_rejected(self):
        self.rejects("attempt_replayed", [event(1), event(2, attempt_id="host_1")])

    def test_command_injection_field_rejected(self):
        self.rejects("receipt_fields_invalid", [event(1, command="rm -rf /tmp")])

    def test_boolean_outcome_rejected(self):
        self.rejects("receipt_outcome_invalid", [event(1, outcome=True)])

    def test_unknown_gate_rejected(self):
        self.rejects("receipt_outcome_invalid", [event(1, gate="execute_shell")])

    def test_invalid_attempt_id_rejected(self):
        self.rejects("attempt_id_invalid", [event(1, attempt_id="unsafe/1")])

    def test_history_entries_bounded(self):
        self.assertEqual(self.plan([event(i) for i in range(16)])["recent_attempt_count"], 16)
        self.rejects("history_invalid", [event(i) for i in range(17)])

    def test_empty_history_must_be_independently_pinned(self):
        out = self.plan([])
        self.assertEqual(out["recent_attempt_count"], 0)
        self.assertEqual(out["scoped_attempt_history_sha256"], hashlib.sha256(b"[]").hexdigest())
        self.assertEqual(out["consecutive_failures_for_target"], 0)

    def test_reject_non_array_history(self):
        self.rejects("history_invalid", {"attempts": []})

    def test_reject_malformed_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timestamp_invalid"):
            self.plan([event(1, recorded_at_utc="2026-02-30T09:00:00Z")])

    def test_original_evidence_unchanged(self):
        before = deepcopy((self.review, self.history))
        self.plan()
        self.assertEqual((self.review, self.history), before)

    def test_fingerprint_covers_scope_and_scoped_history(self):
        plan = self.plan()
        body = dict(plan)
        claimed = body.pop("work_order_fingerprint_sha256")
        self.assertEqual(claimed, _digest(body))
        self.assertEqual(plan["scoped_attempt_history_sha256"], scoped_attempt_history_digest(self.history))
        self.assertEqual(plan["history_scope"]["candidate_sha256"], CHILD)
        self.assertEqual(plan["history_scope"]["commit_sha1"], HEAD)

    def test_deterministic_output(self):
        self.assertEqual(self.plan(), self.plan())

    def test_learning_never_writes_or_authenticates(self):
        hook = self.plan()["learning_hook"]
        self.assertTrue(hook["no_memory_write"])
        self.assertTrue(hook["history_independent_pin_checked"])
        self.assertTrue(hook["history_cross_candidate_receipts_rejected"])
        self.assertFalse(hook["attempt_history_is_authenticated_by_this_component"])

    def test_fail_closed_if_si22_report_pin_is_wrong(self):
        with self.assertRaisesRegex(ValueError, "report_pin_mismatch"):
            self.plan(independently_expected_report_sha256="f" * 64)

    def test_all_pass_still_requires_owner_review(self):
        self.review = make_review({gate: "pass" for gate in GATES})
        out = self.plan([])
        self.assertEqual(out["action"], "request_explicit_owner_review_after_fresh_ref_check")
        self.assertTrue(out["owner_approval_required"])

    def test_changed_order_changes_history_sha_and_fingerprint(self):
        a = self.plan([event(1), event(2)])
        b = self.plan([event(1, attempt_id="alternative"), event(2)])
        self.assertNotEqual(a["scoped_attempt_history_sha256"], b["scoped_attempt_history_sha256"])
        self.assertNotEqual(a["work_order_fingerprint_sha256"], b["work_order_fingerprint_sha256"])


if __name__ == "__main__":
    unittest.main()
