"""Approval validation never imports the provider transport or makes API calls."""
from __future__ import annotations

from contextlib import redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmarks.cognitive_eval import approval


class CognitiveEvalApprovalTests(unittest.TestCase):
    def setUp(self):
        self.request = copy.deepcopy(approval.APPROVED_FIELDS)
        self.request["workflow_base_commit"] = "e9baac52846f4b1ca4f3722f0e7a4009b459b40d"
        directory = Path(approval.__file__).parent
        self.suite = (directory / "tasks.json").read_bytes()
        self.profiles = (directory / "profiles.json").read_bytes()

    def validate(self, request=None, suite=None, profiles=None, approved_suite=None):
        return approval.validate_request(
            self.request if request is None else request,
            self.suite if suite is None else suite,
            self.profiles if profiles is None else profiles,
            self.suite if approved_suite is None else approved_suite,
            self.profiles,
        )

    def test_original_approval_binds_14_requests_per_profile_without_network(self):
        result = self.validate()
        self.assertEqual(result["requests_per_profile"], 14)
        self.assertEqual(result["total_expected_requests"], 28)
        self.assertFalse(result["network_used"])

    def test_unapproved_or_expanded_request_is_rejected(self):
        changes = {
            "schema_version": True,
            "approved_by_user_in_chat": 1,
            "suite_id": "another-suite",
            "profiles": ["luna_low", "luna_low"],
            "requests_per_profile": 15,
            "total_expected_requests": 56,
            "automatic_winner_selection": True,
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                request = {**self.request, field: value}
                with self.assertRaisesRegex(approval.ApprovalError, "approval_request_mismatch:" + field):
                    self.validate(request)
        with self.assertRaisesRegex(approval.ApprovalError, "object_required"):
            self.validate([])

    def test_fresh_approved_base_accepts_the_same_bound_benchmark_inputs(self):
        fresh_base = "111489ce7348d5d4a7f3c5c9a2963f92cef4ec36"
        result = self.validate({**self.request, "workflow_base_commit": fresh_base})
        self.assertEqual(result["workflow_base_commit"], fresh_base)
        self.assertEqual(result["total_expected_requests"], 28)

    def test_base_pin_must_be_a_full_hex_commit_before_git_can_use_it(self):
        for value in (None, True, "main", "HEAD", "--help", "../main", "1" * 39, "g" * 40):
            with self.subTest(value=value), self.assertRaisesRegex(approval.ApprovalError, "full_sha_required"):
                self.validate({**self.request, "workflow_base_commit": value})
        request = dict(self.request)
        request.pop("workflow_base_commit")
        with self.assertRaisesRegex(approval.ApprovalError, "full_sha_required"):
            self.validate(request)

    def test_base_only_cli_prints_only_the_validated_commit(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()) as stdout:
            request_path = Path(directory) / "request.json"
            request_path.write_text(json.dumps(self.request))
            result = approval.main(["--request", str(request_path), "--base-only"])
        self.assertEqual(result, 0)
        self.assertEqual(stdout.getvalue().strip(), self.request["workflow_base_commit"])

    def test_changed_trusted_main_tasks_or_model_settings_are_rejected(self):
        suite = json.loads(self.suite)
        suite["tasks"].append(copy.deepcopy(suite["tasks"][0]))
        with self.assertRaisesRegex(approval.ApprovalError, "benchmark_inputs_changed"):
            self.validate(suite=json.dumps(suite).encode())
        profiles = json.loads(self.profiles)
        profiles["profiles"][0]["model"] = "different-model"
        with self.assertRaisesRegex(approval.ApprovalError, "benchmark_inputs_changed"):
            self.validate(profiles=json.dumps(profiles).encode())

    def test_task_count_is_checked_even_if_both_input_snapshots_match(self):
        suite = json.loads(self.suite)
        suite["tasks"].pop()
        data = json.dumps(suite).encode()
        with self.assertRaisesRegex(approval.ApprovalError, "request_count_mismatch"):
            self.validate(suite=data, approved_suite=data)

    def test_cli_fails_closed_without_request_data(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()) as stdout:
            missing = str(Path(directory) / "missing.json")
            result = approval.main([
                "--request", missing, "--approved-suite", missing, "--approved-profiles", missing,
            ])
        self.assertEqual(result, 1)
        self.assertEqual(json.loads(stdout.getvalue())["error"], "approval_input_unavailable_or_invalid_json")


if __name__ == "__main__":
    unittest.main()
