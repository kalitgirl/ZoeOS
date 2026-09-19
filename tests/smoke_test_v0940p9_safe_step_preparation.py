from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from zoeos_integration.project_state_anchor import _fingerprint as anchor_fingerprint, snapshot_project_state
from zoeos_integration.safe_step_preparation import (
    SafeStepPreparationError,
    prepare_safe_step,
    recompute_preparation_fingerprint,
)


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class SafeStepPreparationTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        release = root / "releases" / "v0.94.0-p8"
        release.mkdir(parents=True)
        artifact = release / "ZoeOS_v0.94.0-p8_stable_step.json"
        payload = {
            "schema": "zoeos.stable-maintenance-step.v1",
            "version": "0.94.0-p8",
            "repository": "kalitgirl/ZoeOS",
        }
        data = canonical(payload) + b"\n"
        artifact.write_bytes(data)
        checksum = release / "SHA256SUMS.txt"
        checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n", encoding="utf-8")
        (root / "zoeos_integration").mkdir()
        (root / "zoeos_integration" / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
        (root / "zoeos_ui").mkdir()
        (root / "zoeos_ui" / "app.js").write_text("console.log('ok');\n", encoding="utf-8")
        (root / "tests").mkdir()
        (root / "tests" / "smoke.py").write_text("assert True\n", encoding="utf-8")
        return temp, root, artifact, checksum

    def snap(self, root: Path, artifact: Path, checksum: Path, commit: str):
        return snapshot_project_state(
            root,
            stable_artifact=artifact.relative_to(root).as_posix(),
            stable_checksum=checksum.relative_to(root).as_posix(),
            current_repository_commit_sha=commit,
            max_files=500,
            max_total_bytes=5_000_000,
        )

    def prepare(self, previous, current):
        return prepare_safe_step(
            previous,
            current,
            expected_previous_fingerprint=previous["fingerprint_sha256"],
            expected_current_fingerprint=current["fingerprint_sha256"],
        )

    def test_unchanged_state_prepares_one_bounded_review_only_step(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        packet = self.prepare(before, before)
        self.assertEqual(packet["status"], "ready_for_review_only_preparation")
        self.assertEqual(packet["delta"]["change_count"], 0)
        self.assertEqual(packet["next_safe_action"], "select_one_bounded_improvement")
        self.assertFalse(packet["authority"]["may_execute_commands"])
        self.assertFalse(packet["authority"]["may_edit_files"])
        self.assertFalse(packet["authority"]["may_persist_memory"])

    def test_integration_change_is_classified_and_gets_required_checks(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (root / "zoeos_integration" / "core.py").write_text("VALUE = 2\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["delta"]["modified"], ["zoeos_integration/core.py"])
        self.assertEqual(packet["change_categories"]["integration"], ["zoeos_integration/core.py"])
        self.assertIn("python -m compileall -q zoeos_integration tests", packet["required_validation"])
        self.assertIn("all tests/smoke_test_v*.py with repository root on PYTHONPATH", packet["required_validation"])
        self.assertEqual(packet["next_safe_action"], "review_delta_and_run_declared_validation")

    def test_ui_change_requests_browser_acceptance(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (root / "zoeos_ui" / "app.js").write_text("console.log('changed');\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertIn("zoeos_ui/app.js", packet["change_categories"]["ui"])
        self.assertIn("browser/runtime acceptance appropriate to changed UI surfaces", packet["required_validation"])

    def test_workflow_change_requests_exact_candidate_remote_validation(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        workflow = root / ".github" / "workflows"
        workflow.mkdir(parents=True)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (workflow / "ci.yml").write_text("name: ci\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["change_categories"]["workflow"], [".github/workflows/ci.yml"])
        self.assertIn("manual review of changed .github/workflows entries", packet["required_validation"])
        self.assertIn("exact-candidate GitHub runtime validation and source snapshot before promotion", packet["required_validation"])

    def test_skill_change_requests_skill_package_validation(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        skills = root / "skills" / "demo"
        skills.mkdir(parents=True)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (skills / "manifest.json").write_text("{}\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["change_categories"]["skills"], ["skills/demo/manifest.json"])
        self.assertIn("python tests/smoke_test_skill_package_layout.py", packet["required_validation"])

    def test_release_addition_is_reviewed_but_not_blocked(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        new_release = root / "releases" / "v0.94.0-p9"
        new_release.mkdir()
        (new_release / "candidate.json").write_text("{}\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["status"], "ready_for_review_only_preparation")
        self.assertEqual(packet["change_categories"]["release_evidence"], ["releases/v0.94.0-p9/candidate.json"])
        self.assertIn("release integrity checks for affected release directories", packet["required_validation"])

    def test_modifying_stable_release_history_blocks(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        payload = json.loads(artifact.read_text(encoding="utf-8"))
        payload["extra"] = "tamper"
        data = canonical(payload) + b"\n"
        artifact.write_bytes(data)
        checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["status"], "blocked")
        self.assertEqual(packet["block_reason"], "immutable_stable_history_changed")
        self.assertIn("releases/v0.94.0-p8/SHA256SUMS.txt", packet["protected_history_changes"])
        self.assertIn("releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json", packet["protected_history_changes"])

    def test_removing_stable_checksum_cannot_form_current_anchor(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        checksum.unlink()
        with self.assertRaises(Exception):
            self.snap(root, artifact, checksum, "b" * 40)
        self.assertEqual(before["stable_version"], "0.94.0-p8")

    def test_tampered_snapshot_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        after = copy.deepcopy(before)
        after["file_count"] += 1
        with self.assertRaises(SafeStepPreparationError):
            self.prepare(before, after)

    def test_different_stable_baselines_are_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        release2 = root / "releases" / "v0.94.0-p7"
        release2.mkdir()
        artifact2 = release2 / "ZoeOS_v0.94.0-p7_stable_step.json"
        payload = {"schema": "zoeos.stable-maintenance-step.v1", "version": "0.94.0-p7", "repository": "kalitgirl/ZoeOS"}
        data = canonical(payload) + b"\n"
        artifact2.write_bytes(data)
        checksum2 = release2 / "SHA256SUMS.txt"
        checksum2.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact2.name}\n", encoding="utf-8")
        after = self.snap(root, artifact2, checksum2, "b" * 40)
        with self.assertRaises(SafeStepPreparationError):
            self.prepare(before, after)

    def test_output_is_deterministic(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (root / "zoeos_integration" / "core.py").write_text("VALUE = 3\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        self.assertEqual(self.prepare(before, after), self.prepare(before, after))

    def test_changed_paths_are_sorted_unique(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (root / "zoeos_integration" / "z.py").write_text("z=1\n", encoding="utf-8")
        (root / "zoeos_integration" / "a.py").write_text("a=1\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        changed = packet["changed_paths"]
        self.assertEqual(changed, sorted(set(changed)))

    def test_packet_binds_both_state_fingerprints_and_current_commit_reference(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (root / "tests" / "smoke.py").write_text("assert 1 == 1\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "c" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["from_project_state_fingerprint"], before["fingerprint_sha256"])
        self.assertEqual(packet["to_project_state_fingerprint"], after["fingerprint_sha256"])
        self.assertEqual(packet["current_repository_commit_sha"], "c" * 40)
        self.assertFalse(packet["repository_commit_matches_tree_verified"])

    def test_learning_hook_is_candidate_only_and_not_persistent(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        snap = self.snap(root, artifact, checksum, "a" * 40)
        packet = self.prepare(snap, snap)
        hook = packet["learning_hook"]
        self.assertEqual(hook["evidence_kind"], "safe_step_preparation")
        self.assertFalse(hook["persistence_authority"])
        self.assertEqual(hook["admission_state"], "candidate_only")
        self.assertIn("validation_outcome_required_before_success_learning", hook["reusable_rules"])

    def test_outcome_record_template_requires_future_validation(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        snap = self.snap(root, artifact, checksum, "a" * 40)
        packet = self.prepare(snap, snap)
        template = packet["outcome_record_template"]
        self.assertEqual(template["result"], "pending_validation")
        self.assertFalse(template["persistence_authority"])
        self.assertEqual(template["required_evidence"], ["validation_receipt", "exact_candidate_state_fingerprint"])

    def test_coherently_rehashed_snapshot_is_rejected_against_retained_fingerprint(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        forged = copy.deepcopy(before)
        retained = forged["fingerprint_sha256"]
        forged["current_repository_commit_sha"] = "c" * 40
        forged["fingerprint_sha256"] = anchor_fingerprint(
            {key: value for key, value in forged.items() if key != "fingerprint_sha256"}
        )
        with self.assertRaisesRegex(SafeStepPreparationError, "current_snapshot_retained_fingerprint_mismatch"):
            prepare_safe_step(
                before,
                forged,
                expected_previous_fingerprint=before["fingerprint_sha256"],
                expected_current_fingerprint=retained,
            )

    def test_checksum_path_outside_artifact_directory_is_protected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        external = root / "attestations" / "p8.sha256"
        external.parent.mkdir()
        external.write_text(checksum.read_text(encoding="utf-8"), encoding="utf-8")
        checksum.unlink()
        before = self.snap(root, artifact, external, "a" * 40)
        external.write_text(
            external.read_text(encoding="utf-8") + "# retained evidence metadata\n",
            encoding="utf-8",
        )
        after = self.snap(root, artifact, external, "b" * 40)
        packet = self.prepare(before, after)
        self.assertEqual(packet["status"], "blocked")
        self.assertIn("attestations/p8.sha256", packet["protected_history_changes"])

    def test_changed_test_path_gets_explicit_focused_validation(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        (root / "tests" / "test_new.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        self.assertIn(
            "execute changed test with repository-declared runner: tests/test_new.py",
            packet["required_validation"],
        )

    def test_nested_test_directory_is_classified_and_requires_focused_execution(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        nested = root / "modules" / "demo" / "tests"
        nested.mkdir(parents=True)
        before = self.snap(root, artifact, checksum, "a" * 40)
        test_path = nested / "test_nested.py"
        test_path.write_text("def test_ok(): assert True\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        relative = "modules/demo/tests/test_nested.py"
        self.assertIn(relative, packet["change_categories"]["tests"])
        self.assertIn(
            f"execute changed test with repository-declared runner: {relative}",
            packet["required_validation"],
        )

    def test_test_support_file_uses_owning_suite_not_direct_execution(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        support_dir = root / "tests" / "browser"
        support_dir.mkdir(parents=True)
        before = self.snap(root, artifact, checksum, "a" * 40)
        support = support_dir / "README.md"
        support.write_text("browser test notes\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        relative = "tests/browser/README.md"
        self.assertIn(relative, packet["change_categories"]["tests"])
        self.assertIn(
            f"run owning test suite for changed test support file: {relative}",
            packet["required_validation"],
        )
        self.assertNotIn(
            f"execute changed test with repository-declared runner: {relative}",
            packet["required_validation"],
        )

    def test_release_source_baseline_test_copy_stays_release_evidence(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        archived = root / "releases" / "source-baselines" / "v0.94.0-p8" / "tests"
        archived.mkdir(parents=True)
        before = self.snap(root, artifact, checksum, "a" * 40)
        archived_path = archived / "test_archived.py.txt"
        archived_path.write_text("archived source bytes\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        relative = "releases/source-baselines/v0.94.0-p8/tests/test_archived.py.txt"
        self.assertIn(relative, packet["change_categories"]["release_evidence"])
        self.assertNotIn(relative, packet["change_categories"]["tests"])

    def test_receipt_template_uses_the_packet_canonical_fingerprint(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        snap = self.snap(root, artifact, checksum, "a" * 40)
        packet = self.prepare(snap, snap)
        expected = recompute_preparation_fingerprint(packet)
        self.assertEqual(packet["fingerprint_sha256"], expected)
        self.assertEqual(
            packet["outcome_record_template"]["preparation_fingerprint_sha256"],
            expected,
        )

    def test_module_contains_no_execution_network_or_dynamic_import_authority(self):
        module = Path(__file__).resolve().parents[1] / "zoeos_integration" / "safe_step_preparation.py"
        source = module.read_text(encoding="utf-8")
        for forbidden in ("subprocess", "socket", "requests", "urllib", "os.system", "exec(", "eval(", "__import__("):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
