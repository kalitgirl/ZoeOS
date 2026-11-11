"""Approval validation never imports the provider transport or makes API calls."""
from __future__ import annotations

from contextlib import redirect_stdout
import copy
from datetime import date
from io import StringIO
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from benchmarks.cognitive_eval import approval


class CognitiveEvalApprovalTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {"GITHUB_ACTIONS": "false"})
        environment.start()
        self.addCleanup(environment.stop)
        self.request = copy.deepcopy(approval.APPROVED_FIELDS)
        self.request["workflow_base_commit"] = "e9baac52846f4b1ca4f3722f0e7a4009b459b40d"
        directory = Path(approval.__file__).parent
        self.suite = (directory / "tasks.json").read_bytes()
        self.profiles = (directory / "profiles.json").read_bytes()
        self.execution = approval.execution_fingerprints(directory.parents[1])
        self.runtime_commit = "a" * 40

    def validate(self, request=None, suite=None, profiles=None, approved_suite=None, approved_profiles=None,
                 execution=None, approved_execution=None):
        return approval.validate_request(
            self.request if request is None else request,
            self.suite if suite is None else suite,
            self.profiles if profiles is None else profiles,
            self.suite if approved_suite is None else approved_suite,
            self.profiles if approved_profiles is None else approved_profiles,
            execution_sha256=self.execution if execution is None else execution,
            approved_execution_sha256=self.execution if approved_execution is None else approved_execution,
            runtime_commit=self.runtime_commit,
        )

    def test_original_approval_binds_14_requests_per_profile_without_network(self):
        result = self.validate()
        self.assertEqual(result["requests_per_profile"], 14)
        self.assertEqual(result["total_expected_requests"], 28)
        self.assertFalse(result["network_used"])
        self.assertEqual(result["actual_checkout_sha"], self.runtime_commit)
        self.assertEqual(result["input_sha256"], approval.APPROVED_INPUT_SHA256)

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

    def test_trusted_main_pin_alias_is_supported_and_conflicts_are_rejected(self):
        request = {**self.request, "trusted_main_commit": self.request["workflow_base_commit"].upper()}
        self.assertEqual(self.validate(request)["request_pin"], self.request["workflow_base_commit"])
        request.pop("workflow_base_commit")
        self.assertEqual(self.validate(request)["request_pin"], request["trusted_main_commit"].lower())
        request["workflow_base_commit"] = "b" * 40
        with self.assertRaisesRegex(approval.ApprovalError, "approval_base_commit_conflict"):
            self.validate(request)

    def test_matching_changed_snapshots_cannot_reuse_the_original_approval(self):
        suite = json.loads(self.suite)
        suite["tasks"][0]["prompt"] = "Run a different task with the same ID."
        data = json.dumps(suite).encode()
        with self.assertRaisesRegex(approval.ApprovalError, "approval_original_inputs_changed"):
            self.validate(suite=data, approved_suite=data)
        profiles = json.loads(self.profiles)
        profiles["profiles"][0]["model"] = "different-model"
        profiles["profiles"][0]["max_output_tokens"] = 32768
        data = json.dumps(profiles).encode()
        with self.assertRaisesRegex(approval.ApprovalError, "approval_original_inputs_changed"):
            self.validate(profiles=data, approved_profiles=data)

    def test_runtime_changes_and_old_pin_drift_are_rejected(self):
        for name in ("benchmarks/cognitive_eval/approval.py", "zoeos_integration/chat_context.py"):
            changed = {**self.execution, name: "0" * 64}
            with self.subTest(name=name), self.assertRaisesRegex(approval.ApprovalError, "approval_unreviewed_execution_changed"):
                self.validate(execution=changed)
        pinned = {**self.execution, "zoeos_integration/chat_context.py": None}
        with self.assertRaisesRegex(approval.ApprovalError, "approval_pinned_execution_snapshot_invalid"):
            self.validate(approved_execution=pinned)
        pinned = {**self.execution, "zoeos_integration/chat_context.py": "0" * 64}
        with self.assertRaisesRegex(approval.ApprovalError, "approval_unreviewed_execution_changed"):
            self.validate(approved_execution=pinned)

    def test_full_tree_covers_initializers_dependencies_data_modes_and_new_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root).decode().strip()
            git("init", "-q")
            names = ("package/__init__.py", "package/approval.py", "package/dependency.py", "runtime.json", "loader")
            for name in (*names, approval.APPROVAL_REGISTRY):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("original")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
            pin = git("rev-parse", "HEAD")
            baseline = approval.execution_fingerprints(root, pin)
            self.assertEqual(approval.execution_fingerprints(root), baseline)
            self.assertNotIn(approval.APPROVAL_REGISTRY, baseline)
            for name in names:
                path = root / name
                path.write_text("changed")
                self.assertNotEqual(approval.execution_fingerprints(root), baseline)
                path.write_text("original")
            path = root / "package/dependency.py"
            path.unlink()
            with self.assertRaisesRegex(approval.ApprovalError, "snapshot_unavailable"):
                approval.execution_fingerprints(root)
            path.symlink_to("__init__.py")
            self.assertNotEqual(approval.execution_fingerprints(root), baseline)
            path.unlink()
            path.write_text("original")
            (root / "loader").chmod(0o755)
            self.assertNotEqual(approval.execution_fingerprints(root), baseline)
            (root / "loader").chmod(0o644)
            (root / approval.APPROVAL_REGISTRY).write_text("new approval")
            self.assertEqual(approval.execution_fingerprints(root), baseline)
            (root / "new_dependency.py").write_text("new")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "new file")
            self.assertNotEqual(approval.execution_fingerprints(root), baseline)

    def run_fixture(self):
        record = {"repository": "owner/repo", "pr_number": 42, "head_sha": "a" * 40,
                  "run_id": "12345", "run_attempt": "2", "request_pin": "b" * 40}
        registry = {"schema_version": 1, "approvals": [record]}
        event = {"action": "opened", "number": 42, "pull_request": {
            "head": {"sha": "a" * 40, "repo": {"full_name": "owner/repo"}},
            "base": {"ref": "main", "repo": {"full_name": "owner/repo"}}}}
        env = {"GITHUB_EVENT_NAME": "pull_request_target", "GITHUB_REPOSITORY": "owner/repo",
               "GITHUB_RUN_ID": "12345", "GITHUB_RUN_ATTEMPT": "2"}
        return registry, event, env

    def test_only_exact_trusted_run_attempt_can_consume_approval(self):
        registry, event, env = self.run_fixture()
        self.assertEqual(approval.validate_run_approval(registry, event, env), registry["approvals"][0])
        for field, value in (("GITHUB_RUN_ID", "67890"), ("GITHUB_RUN_ATTEMPT", "1"),
                             ("GITHUB_RUN_ATTEMPT", "3"), ("GITHUB_REPOSITORY", "other/repo")):
            with self.subTest(field=field, value=value), self.assertRaises(approval.ApprovalError):
                approval.validate_run_approval(registry, event, {**env, field: value})
        for changed in ({**event, "number": 43}, {**event, "action": "reopened"}):
            with self.assertRaises(approval.ApprovalError):
                approval.validate_run_approval(registry, changed, env)
        changed = copy.deepcopy(event)
        changed["pull_request"]["head"]["sha"] = "c" * 40
        with self.assertRaises(approval.ApprovalError):
            approval.validate_run_approval(registry, changed, env)
        for records in ([], registry["approvals"] * 2, [dict(registry["approvals"][0], pr_number=True)]):
            with self.assertRaisesRegex(approval.ApprovalError, "approval_run_not_authorized"):
                approval.validate_run_approval({"schema_version": 1, "approvals": records}, event, env)

    def test_empty_registry_does_not_treat_a_request_as_approval(self):
        _, event, env = self.run_fixture()
        with self.assertRaisesRegex(approval.ApprovalError, "approval_run_not_authorized"):
            approval.validate_run_approval({"schema_version": 1, "approvals": []}, event, env)

    def test_cli_records_observed_git_head_and_rejects_a_false_runtime_sha(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            request = root / "request.json"
            request.write_text(json.dumps(self.request))
            tasks = root / "tasks.json"
            tasks.write_bytes(self.suite)
            profiles = root / "profiles.json"
            profiles.write_bytes(self.profiles)
            execution = root / "execution.json"
            execution.write_text(json.dumps(self.execution))
            provenance = root / "provenance.json"
            args = ["--request", str(request), "--approved-suite", str(tasks),
                    "--approved-profiles", str(profiles), "--approved-execution", str(execution),
                    "--runtime-commit", self.runtime_commit, "--provenance-out", str(provenance)]
            with patch.object(approval.subprocess, "run", return_value=SimpleNamespace(stdout=self.runtime_commit)), patch.object(approval, "execution_fingerprints", return_value=self.execution), redirect_stdout(StringIO()):
                self.assertEqual(approval.main(args), 0)
            self.assertEqual(json.loads(provenance.read_text())["actual_checkout_sha"], self.runtime_commit)
            approved_run = {"request_pin": self.request["workflow_base_commit"], "run_id": "123", "run_attempt": "2"}
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), \
                 patch.object(approval, "actions_approval", return_value=approved_run), \
                 patch.object(approval.subprocess, "run", return_value=SimpleNamespace(stdout=self.runtime_commit)), \
                 patch.object(approval, "execution_fingerprints", return_value=self.execution), redirect_stdout(StringIO()):
                self.assertEqual(approval.main(args), 0)
            self.assertEqual(json.loads(provenance.read_text())["run_approval"], approved_run)
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), \
                 patch.object(approval, "actions_approval", return_value={**approved_run, "request_pin": "c" * 40}), \
                 patch.object(approval.subprocess, "run", return_value=SimpleNamespace(stdout=self.runtime_commit)), \
                 redirect_stdout(StringIO()) as output:
                self.assertEqual(approval.main(args), 1)
            self.assertEqual(json.loads(output.getvalue())["error"], "approval_run_pin_mismatch")

            with patch.object(approval.subprocess, "run", return_value=SimpleNamespace(stdout="b" * 40)), redirect_stdout(StringIO()) as output:
                self.assertEqual(approval.main(args), 1)
            self.assertEqual(json.loads(output.getvalue())["error"], "approval_runtime_commit_mismatch")

    def test_pricing_proof_requires_current_date_matching_profiles_and_rates(self):
        proof = json.loads((Path(approval.__file__).parent / "pricing_verification.json").read_text())
        today = date(2026, 10, 9)
        verified = approval.validate_pricing_verification(self.profiles, proof, today=today)
        self.assertEqual(verified["verified_date"], today.isoformat())
        with self.assertRaisesRegex(approval.ApprovalError, "pricing_verification_not_current"):
            approval.validate_pricing_verification(self.profiles, proof, today=date(2026, 10, 10))
        with self.assertRaisesRegex(approval.ApprovalError, "pricing_verification_profiles_changed"):
            approval.validate_pricing_verification(self.profiles + b"\n", proof, today=today)
        changed = copy.deepcopy(proof)
        changed["rates"]["gpt-6-luna"]["output"] = 999
        with self.assertRaisesRegex(approval.ApprovalError, "pricing_verification_rates_mismatch"):
            approval.validate_pricing_verification(self.profiles, changed, today=today)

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
