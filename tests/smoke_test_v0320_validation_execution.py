from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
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
        # A docs-only scope avoids recursively selecting this very regression test.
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


if __name__ == "__main__":
    unittest.main()
