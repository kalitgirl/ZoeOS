"""Read-only si23 validation work-order regression tests (no project commands)."""
import copy
import unittest

from skills.evolution.stable_integration_evidence_gate import (
    SCHEMA as REVIEW_SCHEMA, _AUTHORITY as DENY, _GATE_NAMES as GATES,
    digest as si22_digest,
)
from skills.evolution.stable_integration_work_order import (
    SCHEMA, StableIntegrationWorkOrderError, _digest,
    prepare_integration_work_order,
)

CHILD = "a" * 64
PARENT = "b" * 64
HEAD = "c" * 40
REPO = "kalitgirl/ZoeOS"
TIME = "2026-10-25T09:00:00Z"


def fixture(state="not_run"):
    gates = {g: state for g in GATES}
    return make_review(gates)


def make_review(gates):
    fails = [g for g in GATES if gates[g] == "fail"]
    missing = [g for g in GATES if gates[g] == "not_run"]
    state = ("blocked_failed_validation" if fails else
             "blocked_incomplete_validation" if missing else
             "ready_for_explicit_owner_review_only")
    step = {
        "blocked_failed_validation": "stop_and_review_failed_checks",
        "blocked_incomplete_validation": "run_missing_checks_in_isolated_checkout",
        "ready_for_explicit_owner_review_only": "obtain_fresh_ref_check_and_owner_approval",
    }[state]
    review = {
        "schema": REVIEW_SCHEMA,
        "component_version": "0.1.0",
        "state": state,
        "next_safe_step": step,
        "repository": REPO,
        "candidate_version": "0.94.0-p17-si22",
        "parent_version": "0.94.0-p17-si21",
        "candidate_sha256": CHILD,
        "parent_sha256": PARENT,
        "pinned_preflight_fingerprint_sha256": "d" * 64,
        "host_evidence_sha256": "e" * 64,
        "gate_results": dict(gates),
        "failed_gates": fails,
        "not_run_gates": missing,
        "owner_approval_required": True,
        "production_integrated": False,
        "authority": dict(DENY),
        "learning_hook": {
            "state": "proposed_observation_not_written",
            "reason_codes": ["validation_failed_" + g for g in fails] +
                            ["validation_missing_" + g for g in missing],
            "next_step_requires_fresh_trusted_host_observation": True,
        },
        "limits": "No production authorization.",
    }
    review["report_fingerprint_sha256"] = si22_digest(review)
    return review


class WorkOrderTests(unittest.TestCase):
    def setUp(self):
        self.review = fixture()

    def call(self, **overrides):
        params = {
            "pinned_review": self.review,
            "independently_expected_report_sha256": _digest(self.review),
            "expected_candidate_sha256": CHILD,
            "expected_repository": REPO,
            "observed_branch_ref": "refs/heads/evolution-p17-si22-app-integration-gate-20261024",
            "observed_commit_sha1": HEAD,
            "host_observed_at_utc": TIME,
            "host_now_utc": "2026-10-25T09:03:00Z",
        }
        params.update(overrides)
        return prepare_integration_work_order(**params)

    def reject(self, code=None, **overrides):
        with self.assertRaises(StableIntegrationWorkOrderError) as raised:
            self.call(**overrides)
        if code:
            self.assertIn(code, str(raised.exception))

    def test_all_unrun_prioritizes_source_review(self):
        out = self.call()
        self.assertEqual(out["target_gate"], "source_review")
        self.assertEqual(out["action"], "collect_next_missing_gate_in_isolated_checkout")
        self.assertEqual(out["not_run_gates"], list(GATES))
        self.assertEqual(out["schema"], SCHEMA)

    def test_one_completed_check_selects_next(self):
        gates = {g: "not_run" for g in GATES}
        gates["source_review"] = "pass"
        self.review = make_review(gates)
        self.assertEqual(self.call()["target_gate"], "checkout_clean")

    def test_missing_prerequisite_list(self):
        gates = {g: "pass" for g in GATES}
        gates["source_review"] = "not_run"
        gates["application_smoke"] = "fail"
        self.review = make_review(gates)
        out = self.call()
        self.assertEqual(out["target_gate"], "application_smoke")
        self.assertEqual(out["blocking_prerequisites"], ["source_review"])

    def test_failure_takes_priority_over_missing(self):
        gates = {g: "not_run" for g in GATES}
        gates["remote_ci"] = "fail"
        self.review = make_review(gates)
        out = self.call()
        self.assertEqual(out["target_gate"], "remote_ci")
        self.assertEqual(out["action"], "inspect_failed_gate_with_trusted_host")

    def test_repeated_failure_three_attempts_escalates(self):
        gates = {g: "pass" for g in GATES}
        gates["xcode_build"] = "fail"
        self.review = make_review(gates)
        hist = [{"gate": "xcode_build", "outcome": "fail", "attempt_id": "r"+str(i)} for i in range(3)]
        out = self.call(recent_attempts=hist)
        self.assertEqual(out["action"], "stop_repeated_failures_request_owner_review")
        self.assertEqual(out["recorded_failures_for_target"], 3)

    def test_two_failures_do_not_reach_limit(self):
        self.review = make_review({g: ("fail" if g == "xcode_build" else "pass") for g in GATES})
        hist = [{"gate": "xcode_build", "outcome": "fail", "attempt_id": "retry_"+str(i)} for i in range(2)]
        self.assertEqual(self.call(recent_attempts=hist)["action"], "inspect_failed_gate_with_trusted_host")

    def test_other_gate_failures_do_not_count_for_target(self):
        self.review = make_review({g: ("fail" if g == "xcode_build" else "pass") for g in GATES})
        hist = [{"gate": "remote_ci", "outcome": "fail", "attempt_id": "r"+str(i)} for i in range(3)]
        self.assertEqual(self.call(recent_attempts=hist)["recorded_failures_for_target"], 0)

    def test_all_pass_only_owner_review(self):
        self.review = fixture("pass")
        out = self.call()
        self.assertIsNone(out["target_gate"])
        self.assertEqual(out["action"], "request_explicit_owner_review_after_fresh_ref_check")
        self.assertTrue(out["owner_approval_required"])
        self.assertFalse(out["production_integrated"])

    def test_all_authority_denied(self):
        self.assertEqual(self.call()["authority"], DENY)
        self.assertEqual(len(self.call()["authority"]), 10)
        self.assertFalse(any(self.call()["authority"].values()))

    def test_proposed_memory_not_written(self):
        hook = self.call()["learning_hook"]
        self.assertEqual(hook["state"], "proposed_observation_not_written")
        self.assertTrue(hook["no_memory_write"])

    def test_output_deterministic_and_fingerprinted(self):
        first, second = self.call(), self.call()
        self.assertEqual(first, second)
        body = dict(first)
        claimed = body.pop("work_order_fingerprint_sha256")
        self.assertEqual(claimed, _digest(body))

    def test_separate_input_pin_wrong(self):
        self.reject("report_pin_mismatch", independently_expected_report_sha256="0" * 64)

    def test_changed_report_cannot_match_earlier_pin(self):
        old = _digest(self.review)
        self.review["gate_results"]["xcode_build"] = "pass"
        self.reject("report_pin_mismatch", independently_expected_report_sha256=old)

    def test_changed_self_fingerprint_rejected(self):
        self.review["report_fingerprint_sha256"] = "0" * 64
        self.reject("embedded_fingerprint_mismatch")

    def test_wrong_candidate(self):
        self.reject("candidate_binding_mismatch", expected_candidate_sha256="9" * 64)

    def test_wrong_repository(self):
        self.reject("repository_binding_mismatch", expected_repository="someone/Else")

    def test_malformed_candidate_pin(self):
        self.reject("candidate_pin_invalid", expected_candidate_sha256="not-sha")

    def test_invalid_report_pin(self):
        self.reject("report_pin_invalid", independently_expected_report_sha256="f" * 63)

    def test_invalid_sha1(self):
        self.reject("commit_invalid", observed_commit_sha1="c" * 39)

    def test_bad_repository_with_traversal(self):
        self.reject("repository_invalid", expected_repository="../ZoeOS")

    def test_bad_ref_rejected(self):
        for bad in ("main", "refs/heads/a..b", "refs/heads/foo.lock", "refs/heads/a//b", "refs/heads/evil;sh"):
            with self.subTest(ref=bad):
                self.reject("branch_invalid", observed_branch_ref=bad)

    def test_future_head_observation_rejected(self):
        self.reject("head_observation_stale_or_future", host_observed_at_utc="2026-10-25T09:03:01Z")

    def test_stale_head_observation_rejected(self):
        self.reject("head_observation_stale_or_future", host_now_utc="2026-10-25T09:05:01Z")

    def test_exact_five_minute_boundary(self):
        self.assertEqual(self.call(host_now_utc="2026-10-25T09:05:00Z")["head_observation_age_seconds"], 300)

    def test_invalid_date(self):
        self.reject("timestamp_invalid", host_observed_at_utc="2026-02-30T09:00:00Z")

    def test_extra_report_fields_rejected(self):
        self.review["may_promote"] = True
        self.reject("report_fields_invalid")

    def test_report_authority_tamper_rejected_even_with_repin(self):
        self.review["authority"]["may_push"] = True
        self.review["report_fingerprint_sha256"] = si22_digest({k: v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("authority_invalid")

    def test_numeric_zero_cannot_impersonate_false_authority(self):
        self.review["authority"]["may_push"] = 0
        self.review["report_fingerprint_sha256"] = si22_digest({k: v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("authority_invalid")

    def test_report_schema_rejects_different(self):
        self.review["schema"] = "unknown"
        self.review["report_fingerprint_sha256"] = si22_digest({k:v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("report_schema_invalid")

    def test_summary_inconsistency_rejected(self):
        self.review["failed_gates"] = ["xcode_build"]
        self.review["report_fingerprint_sha256"] = si22_digest({k:v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("failed_gates_inconsistent")

    def test_missing_summary_inconsistency_rejected(self):
        self.review["not_run_gates"] = []
        self.review["report_fingerprint_sha256"] = si22_digest({k:v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("missing_gates_inconsistent")

    def test_state_inconsistent_rejected(self):
        self.review["state"] = "ready_for_explicit_owner_review_only"
        self.review["report_fingerprint_sha256"] = si22_digest({k:v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("state_inconsistent")

    def test_learning_hook_tamper_rejected(self):
        self.review["learning_hook"]["state"] = "written"
        self.review["report_fingerprint_sha256"] = si22_digest({k:v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("learning_hook_inconsistent")

    def test_boolean_gate_is_invalid(self):
        self.review["gate_results"]["source_review"] = True
        self.review["report_fingerprint_sha256"] = si22_digest({k:v for k,v in self.review.items() if k != "report_fingerprint_sha256"})
        self.reject("gate_value_invalid")

    def test_duplicate_attempt_id_rejected(self):
        self.reject("history_replay", recent_attempts=[
            {"gate": "source_review", "outcome": "fail", "attempt_id": "1"},
            {"gate": "xcode_build", "outcome": "pass", "attempt_id": "1"},
        ])

    def test_attempt_command_rejected(self):
        self.reject("history_entry_invalid", recent_attempts=[{
            "gate": "source_review", "outcome": "pass", "attempt_id": "x;rm -rf /",
        }])

    def test_attempt_extra_field_rejected(self):
        self.reject("history_entry_invalid", recent_attempts=[{
            "gate": "source_review", "outcome": "pass", "attempt_id": "one", "shell": "bash",
        }])

    def test_history_limit(self):
        self.reject("history_invalid", recent_attempts=[{
            "gate": "source_review", "outcome": "fail", "attempt_id": str(i),
        } for i in range(17)])

    def test_history_does_not_modify_input(self):
        attempts = [{"gate": "source_review", "outcome": "fail", "attempt_id": "u1"}]
        before_review, before_attempts = copy.deepcopy(self.review), copy.deepcopy(attempts)
        self.call(recent_attempts=attempts)
        self.assertEqual(self.review, before_review)
        self.assertEqual(attempts, before_attempts)


if __name__ == "__main__":
    unittest.main()
