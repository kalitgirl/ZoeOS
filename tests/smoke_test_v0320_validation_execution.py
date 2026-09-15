from __future__ import annotations

import hashlib
import json
import copy
import shutil
import time
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from zoeos_integration.safe_step_orchestrator import prepare_safe_step
from zoeos_integration.validation_execution import (
    ValidationExecutionError,
    execute_declared_tests,
    execute_safe_step_validation,
    verify_validation_receipt,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE_REVISION = "1" * 40  # synthetic trusted-caller revision; exact Git binding is proven by CI/release evidence
FIXTURE = "tests/smoke_test_validation_execution_fixture.py"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ValidationExecutionTests(unittest.TestCase):
    def test_low_level_receipt_binds_successful_exact_test(self):
        package_fp = "1" * 64
        artifact = "2" * 64
        receipt = execute_declared_tests(
            ROOT,
            source_revision=SOURCE_REVISION,
            package_fingerprint_sha256=package_fp,
            candidate_artifact_sha256=artifact,
            test_paths=[FIXTURE],
        )
        self.assertTrue(receipt["all_passed"])
        self.assertEqual(receipt["tests"][0]["exit_code"], 0)
        self.assertFalse(receipt["tests"][0]["timed_out"])
        self.assertTrue(receipt["tests"][0]["file_unchanged_during_execution"])
        verified = verify_validation_receipt(
            ROOT, receipt,
            expected_source_revision=SOURCE_REVISION,
            expected_package_fingerprint_sha256=package_fp,
            expected_candidate_artifact_sha256=artifact,
            expected_test_paths=[FIXTURE],
        )
        self.assertTrue(verified["ok"], verified)

    def test_tampered_receipt_is_rejected(self):
        receipt = execute_declared_tests(
            ROOT, source_revision=SOURCE_REVISION,
            package_fingerprint_sha256="3" * 64,
            candidate_artifact_sha256="4" * 64,
            test_paths=[FIXTURE],
        )
        receipt["tests"][0]["exit_code"] = 9
        checked = verify_validation_receipt(
            ROOT, receipt,
            expected_source_revision=SOURCE_REVISION,
            expected_package_fingerprint_sha256="3" * 64,
            expected_candidate_artifact_sha256="4" * 64,
            expected_test_paths=[FIXTURE],
        )
        self.assertFalse(checked["ok"])
        self.assertIn("receipt_fingerprint_mismatch", checked["blockers"])

    def test_arbitrary_paths_and_duplicate_tests_are_rejected(self):
        kwargs = dict(
            project_root=ROOT, source_revision=SOURCE_REVISION,
            package_fingerprint_sha256="5" * 64,
            candidate_artifact_sha256="6" * 64,
        )
        with self.assertRaisesRegex(ValidationExecutionError, "test_path_not_policy_allowed"):
            execute_declared_tests(test_paths=["run_zoeos.py"], **kwargs)
        with self.assertRaisesRegex(ValidationExecutionError, "duplicate_test_path"):
            execute_declared_tests(test_paths=[FIXTURE, FIXTURE], **kwargs)

    def test_symlink_test_is_rejected(self):
        link = ROOT / "tests" / "smoke_test_v0320_temp_symlink.py"
        try:
            link.symlink_to(ROOT / FIXTURE)
            with self.assertRaisesRegex(ValidationExecutionError, "test_symlink_rejected"):
                execute_declared_tests(
                    ROOT, source_revision=SOURCE_REVISION,
                    package_fingerprint_sha256="7" * 64,
                    candidate_artifact_sha256="8" * 64,
                    test_paths=[link.relative_to(ROOT).as_posix()],
                )
        finally:
            if link.is_symlink():
                link.unlink()

    def test_failure_and_timeout_cannot_count_as_pass(self):
        policy_path = ROOT / "VALIDATION_EXECUTION_POLICY.json"
        policy = json.loads(policy_path.read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            local_policy = dict(policy)
            local_policy["per_test_timeout_seconds"] = 1
            (root / "VALIDATION_EXECUTION_POLICY.json").write_text(json.dumps(local_policy))
            (root / "tests" / "smoke_test_vx_fail.py").write_text("raise SystemExit(7)\n")
            (root / "tests" / "smoke_test_vx_slow.py").write_text("import time; time.sleep(3)\n")
            fail = execute_declared_tests(
                root, source_revision=SOURCE_REVISION,
                package_fingerprint_sha256="9" * 64,
                candidate_artifact_sha256="a" * 64,
                test_paths=["tests/smoke_test_vx_fail.py"],
            )
            self.assertFalse(fail["all_passed"])
            self.assertEqual(fail["tests"][0]["exit_code"], 7)
            slow = execute_declared_tests(
                root, source_revision=SOURCE_REVISION,
                package_fingerprint_sha256="b" * 64,
                candidate_artifact_sha256="c" * 64,
                test_paths=["tests/smoke_test_vx_slow.py"],
            )
            self.assertFalse(slow["all_passed"])
            self.assertTrue(slow["tests"][0]["timed_out"])

    def test_safe_step_integration_executes_only_declared_fixture(self):
        # A fixture-only scope avoids recursively selecting this regression test.
        package = prepare_safe_step(
            ROOT,
            repository_commit_sha=SOURCE_REVISION,
            touched_files=[FIXTURE],
            additional_tests=[FIXTURE],
        )
        self.assertTrue(package["prepared_for_trusted_review"], package["blockers"])
        self.assertEqual(package["validation_plan"]["test_paths"], [FIXTURE])
        artifact = sha(b"candidate-source-artifact-v0.32.0")
        result = execute_safe_step_validation(
            ROOT, package,
            current_repository_commit_sha=SOURCE_REVISION,
            expected_package_fingerprint_sha256=package["fingerprint_sha256"],
            candidate_artifact_sha256=artifact,
        )
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["package_verification"]["ok"])
        self.assertEqual([x["test_path"] for x in result["receipt"]["tests"]], [FIXTURE])
        self.assertTrue(result["receipt_verification"]["ok"])

    def test_policy_forbids_shell_and_repository_mutation(self):
        policy = json.loads((ROOT / "VALIDATION_EXECUTION_POLICY.json").read_text())
        self.assertFalse(policy["shell"])
        authority = policy["authority"]
        self.assertTrue(authority["may_execute_declared_tests"])
        for key in ("may_execute_arbitrary_commands", "may_use_shell", "may_edit_source",
                    "may_stage_or_push", "may_merge", "may_promote"):
            self.assertFalse(authority[key])

    def local_root(self, directory, scripts, **policy_changes):
        root = Path(directory)
        (root / "tests").mkdir(exist_ok=True)
        policy = json.loads((ROOT / "VALIDATION_EXECUTION_POLICY.json").read_text())
        policy.update(policy_changes)
        (root / "VALIDATION_EXECUTION_POLICY.json").write_text(json.dumps(policy))
        for name, code in scripts.items():
            (root / name).write_text(code)
        return root

    def execute(self, root, paths):
        return execute_declared_tests(root, source_revision=SOURCE_REVISION,
                                      package_fingerprint_sha256="1" * 64,
                                      candidate_artifact_sha256="2" * 64, test_paths=paths)

    def verify(self, root, receipt, paths):
        return verify_validation_receipt(root, receipt,
                                         expected_source_revision=SOURCE_REVISION,
                                         expected_package_fingerprint_sha256="1" * 64,
                                         expected_candidate_artifact_sha256="2" * 64,
                                         expected_test_paths=paths)

    def test_output_digests_match_actual_streams(self):
        name = "tests/smoke_test_voutput.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = self.local_root(tmp, {name: "import sys\nsys.stdout.write('hello')\nsys.stderr.write('error')\n"})
            receipt = self.execute(root, [name])
            item = receipt["tests"][0]
            self.assertEqual(item["stdout_sha256"], sha(b"hello"))
            self.assertEqual(item["stderr_sha256"], sha(b"error"))
            self.assertEqual((item["stdout_bytes"], item["stderr_bytes"]), (5, 5))
            self.assertTrue(self.verify(root, receipt, [name])["ok"])

    def test_output_overflow_is_bounded_and_cannot_pass(self):
        for stream in ("stdout", "stderr"):
            with self.subTest(stream=stream), tempfile.TemporaryDirectory() as tmp:
                name = "tests/smoke_test_voutput.py"
                root = self.local_root(tmp, {name: "import sys\nsys." + stream + ".write('x' * 100000)\n"}, max_output_bytes_per_stream=1024)
                receipt = self.execute(root, [name]);item = receipt["tests"][0]
                self.assertFalse(receipt["all_passed"])
                self.assertTrue(item["output_limit_exceeded"])
                self.assertFalse(item["output_complete"])
                self.assertEqual(item[stream + "_bytes"], 1024)
                self.assertEqual(item[stream + "_sha256"], sha(b"x" * 1024))
                self.assertFalse(self.verify(root, receipt, [name])["ok"])

    def test_timeout_terminates_child_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = "tests/smoke_test_vchild.py"
            child = "import time;from pathlib import Path;time.sleep(1.3);Path('escaped').write_text('bad')"
            code = "import subprocess,sys,time\nsubprocess.Popen([sys.executable, '-c', " + repr(child) + "])\ntime.sleep(3)\n"
            root = self.local_root(tmp, {name: code}, per_test_timeout_seconds=1)
            receipt = self.execute(root, [name])
            self.assertTrue(receipt["tests"][0]["timed_out"])
            self.assertFalse(self.verify(root, receipt, [name])["ok"])
            time.sleep(0.5)
            self.assertFalse((root / "escaped").exists())

    def test_runner_exception_reaps_started_process(self):
        from zoeos_integration import validation_execution as execution
        started = []
        popen = execution.subprocess.Popen

        def capture(*args, **kwargs):
            process = popen(*args, **kwargs)
            started.append(process)
            return process

        with tempfile.TemporaryDirectory() as tmp:
            name = "tests/smoke_test_vwait.py"
            root = self.local_root(tmp, {name: "import time\ntime.sleep(10)\n"})
            with mock.patch.object(execution.subprocess, "Popen", side_effect=capture), mock.patch.object(execution.selectors.DefaultSelector, "select", side_effect=RuntimeError("read failed")):
                with self.assertRaisesRegex(RuntimeError, "read failed"):
                    self.execute(root, [name])
            self.assertEqual(len(started), 1)
            self.assertIsNotNone(started[0].poll())

    def test_mismatched_approved_digest_never_starts_process(self):
        with mock.patch("zoeos_integration.validation_execution.subprocess.Popen") as spawn:
            with self.assertRaisesRegex(ValidationExecutionError, "declared_test_snapshot_drift"):
                execute_declared_tests(ROOT, source_revision=SOURCE_REVISION,
                                       package_fingerprint_sha256="1" * 64,
                                       candidate_artifact_sha256="2" * 64,
                                       test_paths=[FIXTURE], expected_test_sha256={FIXTURE: "0" * 64})
            spawn.assert_not_called()

    def test_successful_parent_cannot_leave_background_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = "tests/smoke_test_vchild.py"
            child = "import time;from pathlib import Path;time.sleep(0.4);Path('escaped').write_text('bad')"
            code = "import subprocess,sys\nsubprocess.Popen([sys.executable, '-c', " + repr(child) + "], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            root = self.local_root(tmp, {name: code})
            receipt = self.execute(root, [name])
            self.assertTrue(receipt["tests"][0]["descendants_terminated"])
            self.assertFalse(receipt["all_passed"])
            time.sleep(0.6)
            self.assertFalse((root / "escaped").exists())

    def test_resealed_malformed_receipts_fail_closed(self):
        receipt = self.execute(ROOT, [FIXTURE])
        mutations = [
            lambda r: r.update(runner={"kind": "arbitrary", "shell": True}),
            lambda r: r.update(runner={"kind": "current_python_interpreter", "shell": 0}),
            lambda r: r.update(component_version="invalid"),
            lambda r: r.update(policy_version="invalid"),
            lambda r: r["authority"].update(may_use_shell=0),
            lambda r: r["tests"][0].pop("stdout_sha256"),
            lambda r: r["tests"][0].update(stderr_sha256="not-a-digest"),
            lambda r: r["tests"][0].update(exit_code=False),
            lambda r: r["tests"][0].update(elapsed_ms=-1),
            lambda r: r["tests"][0].update(stdout_bytes=True),
            lambda r: r["tests"][0].update(stderr_bytes=1000000000),
            lambda r: r["tests"][0].update(output_complete=False),
            lambda r: r["tests"][0].update(output_limit_exceeded=True),
            lambda r: r["tests"].append(None),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                value = copy.deepcopy(receipt);mutate(value);value.pop("fingerprint_sha256")
                value["fingerprint_sha256"] = sha(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode())
                self.assertFalse(self.verify(ROOT, value, [FIXTURE])["ok"])
        for value in (None, [], {"tests": "wrong"}, {"elapsed_ms": float("nan")}):
            self.assertFalse(self.verify(ROOT, value, [FIXTURE])["ok"])

    def test_a_test_cannot_replace_a_later_approved_test(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project";shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            first, second = "tests/smoke_test_va_change.py", "tests/smoke_test_vb_target.py"
            (root / second).write_text("print('approved')\n")
            replacement = "from pathlib import Path\nPath('replacement_executed').touch()\n"
            (root / first).write_text("from pathlib import Path\nPath(" + repr(second) + ").write_text(" + repr(replacement) + ")\n")
            package = prepare_safe_step(root, repository_commit_sha=SOURCE_REVISION, touched_files=[first, second], additional_tests=[first, second])
            self.assertTrue(package["prepared_for_trusted_review"], package["blockers"])
            with self.assertRaisesRegex(ValidationExecutionError, "declared_test_snapshot_drift"):
                execute_safe_step_validation(root, package, current_repository_commit_sha=SOURCE_REVISION, expected_package_fingerprint_sha256=package["fingerprint_sha256"], candidate_artifact_sha256="2" * 64)
            self.assertFalse((root / "replacement_executed").exists())

    def test_source_changes_during_validation_invalidate_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project";shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            first, target = "tests/smoke_test_va_change.py", "tests/smoke_test_vb_target.py"
            (root / target).write_text("print('approved')\n")
            (root / first).write_text("from pathlib import Path\nPath(" + repr(target) + ").write_text(\"print('changed')\\n\")\n")
            package = prepare_safe_step(root, repository_commit_sha=SOURCE_REVISION, touched_files=[first, target], additional_tests=[first])
            self.assertTrue(package["prepared_for_trusted_review"], package["blockers"])
            result = execute_safe_step_validation(root, package, current_repository_commit_sha=SOURCE_REVISION, expected_package_fingerprint_sha256=package["fingerprint_sha256"], candidate_artifact_sha256="2" * 64)
            self.assertFalse(result["ok"])
            self.assertFalse(result["post_execution_package_verification"]["ok"])
            self.assertFalse(result["source_snapshot_unchanged"])

    def test_execution_policy_drift_after_preparation_prevents_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project";shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            package = prepare_safe_step(root, repository_commit_sha=SOURCE_REVISION, touched_files=[FIXTURE], additional_tests=[FIXTURE])
            self.assertTrue(package["prepared_for_trusted_review"], package["blockers"])
            policy = json.loads((root / "VALIDATION_EXECUTION_POLICY.json").read_text())
            policy["per_test_timeout_seconds"] += 1
            (root / "VALIDATION_EXECUTION_POLICY.json").write_text(json.dumps(policy))
            with mock.patch("zoeos_integration.validation_execution.subprocess.Popen") as spawn:
                with self.assertRaisesRegex(ValidationExecutionError, "safe_step_package_revalidation_failed"):
                    execute_safe_step_validation(root, package, current_repository_commit_sha=SOURCE_REVISION, expected_package_fingerprint_sha256=package["fingerprint_sha256"], candidate_artifact_sha256="2" * 64)
                spawn.assert_not_called()

    def test_missing_test_after_execution_is_failed_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = "tests/smoke_test_vdelete.py"
            root = self.local_root(tmp, {name: "from pathlib import Path\nPath(__file__).unlink()\n"})
            receipt = self.execute(root, [name])
            self.assertFalse(receipt["all_passed"])
            self.assertFalse(self.verify(root, receipt, [name])["ok"])

    def test_receipt_rejects_drift_and_wrong_bindings(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = "tests/smoke_test_vdrift.py";root = self.local_root(tmp, {name: "print('ok')\n"})
            receipt = self.execute(root, [name])
            for key in ("source_revision", "package_fingerprint_sha256", "candidate_artifact_sha256"):
                value = copy.deepcopy(receipt);value[key] = "a" * len(value[key])
                self.assertFalse(self.verify(root, value, [name])["ok"])
            (root / name).write_text("print('changed')\n")
            self.assertFalse(self.verify(root, receipt, [name])["ok"])

    def test_original_manifest_contracts_are_preserved(self):
        manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
        for key in ("cognitive_transport", "internet", "uploads", "extensibility"):
            self.assertIsInstance(manifest[key], dict)
        self.assertEqual(manifest["cognitive_transport"]["primary_protocol"], "openai_responses")
        self.assertTrue(manifest["cognitive_core"]["safe_step_packages_are_dry_run_only"])
        self.assertTrue(manifest["cognitive_core"]["stable_baseline_skipped_verified_candidate_rejected"])


if __name__ == "__main__":
    unittest.main()
