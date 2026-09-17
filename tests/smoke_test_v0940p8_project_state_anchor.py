from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from zoeos_integration.project_state_anchor import (
    ProjectStateAnchorError,
    diff_project_states,
    snapshot_project_state,
)


def canonical(payload):
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


class ProjectStateAnchorTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        release = root / "releases" / "v0.94.0-p7"
        release.mkdir(parents=True)
        artifact = {
            "schema": "zoeos.stable-maintenance-step.v1",
            "version": "0.94.0-p7",
            "repository": "kalitgirl/ZoeOS",
            "status": "verified_test_fixture",
            "authority_added": False,
        }
        artifact_bytes = canonical(artifact) + b"\n"
        artifact_path = release / "ZoeOS_v0.94.0-p7_stable_step.json"
        artifact_path.write_bytes(artifact_bytes)
        digest = hashlib.sha256(artifact_bytes).hexdigest()
        checksum_path = release / "SHA256SUMS.txt"
        checksum_path.write_text(f"{digest}  {artifact_path.name}\n", encoding="utf-8")
        (root / "zoeos_integration").mkdir()
        (root / "zoeos_integration" / "a.py").write_text("A=1\n", encoding="utf-8")
        (root / "tests").mkdir()
        (root / "tests" / "x.txt").write_text("x\n", encoding="utf-8")
        return temp, root, artifact_path, checksum_path

    def snap(self, root, artifact_path, checksum_path, **kwargs):
        current = kwargs.pop("current_repository_commit_sha", "a" * 40)
        return snapshot_project_state(
            root,
            stable_artifact=artifact_path.relative_to(root).as_posix(),
            stable_checksum=checksum_path.relative_to(root).as_posix(),
            current_repository_commit_sha=current,
            **kwargs,
        )

    def test_snapshot_is_deterministic_and_binds_verified_stable_release(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        first = self.snap(root, artifact, checksum)
        second = self.snap(root, artifact, checksum)
        self.assertEqual(first, second)
        self.assertEqual(first["stable_version"], "0.94.0-p7")
        self.assertEqual(first["stable_repository"], "kalitgirl/ZoeOS")
        self.assertEqual(first["current_repository_commit_sha"], "a" * 40)
        self.assertFalse(first["repository_commit_matches_tree_verified"])
        self.assertEqual(first["repository_commit_role"], "external_reference_only")
        self.assertGreater(first["file_count"], 0)
        self.assertFalse(first["authority"]["may_edit_files"])
        self.assertFalse(first["authority"]["may_execute_commands"])
        self.assertFalse(first["authority"]["may_persist_memory"])

    def test_modified_file_changes_fingerprint_and_is_reported(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum)
        (root / "zoeos_integration" / "a.py").write_text("A=2\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, current_repository_commit_sha="b" * 40)
        delta = diff_project_states(before, after)
        self.assertNotEqual(before["tree_fingerprint_sha256"], after["tree_fingerprint_sha256"])
        self.assertEqual(delta["modified"], ["zoeos_integration/a.py"])
        self.assertEqual(delta["next_safe_action"], "review_project_state_delta_before_next_step")

    def test_added_and_removed_paths_are_reported(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum)
        (root / "new.txt").write_text("new\n", encoding="utf-8")
        (root / "tests" / "x.txt").unlink()
        after = self.snap(root, artifact, checksum)
        delta = diff_project_states(before, after)
        self.assertEqual(delta["added"], ["new.txt"])
        self.assertEqual(delta["removed"], ["tests/x.txt"])

    def test_unchanged_state_prepares_review_only_next_step(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        snap = self.snap(root, artifact, checksum)
        delta = diff_project_states(snap, snap)
        self.assertEqual(delta["change_count"], 0)
        self.assertEqual(delta["next_safe_action"], "prepare_next_review_only_safe_step")
        self.assertFalse(delta["authority"]["may_execute_commands"])

    def test_bad_stable_checksum_fails_closed(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        checksum.write_text(f"{'0'*64}  {artifact.name}\n", encoding="utf-8")
        with self.assertRaisesRegex(ProjectStateAnchorError, "stable_artifact_checksum_mismatch"):
            self.snap(root, artifact, checksum)

    def test_ambiguous_checksum_entry_fails_closed(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        checksum.write_text(f"{digest}  {artifact.name}\n{digest}  {artifact.name}\n", encoding="utf-8")
        with self.assertRaisesRegex(ProjectStateAnchorError, "stable_checksum_entry_missing_or_ambiguous"):
            self.snap(root, artifact, checksum)

    def test_wrong_repository_artifact_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        payload = json.loads(artifact.read_text())
        payload["repository"] = "someone/Else"
        data = canonical(payload) + b"\n"
        artifact.write_bytes(data)
        checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n", encoding="utf-8")
        with self.assertRaisesRegex(ProjectStateAnchorError, "stable_artifact_repository_mismatch"):
            self.snap(root, artifact, checksum)

    def test_absolute_traversal_backslash_and_ambiguous_paths_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        for bad in ("../outside.json", str(artifact.resolve()), "releases\\v0.94.0-p7\\x.json", "releases//x.json", "releases/./x.json"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ProjectStateAnchorError, "path_must_be_safe_relative"):
                    snapshot_project_state(
                        root,
                        stable_artifact=bad,
                        stable_checksum=checksum.relative_to(root).as_posix(),
                        current_repository_commit_sha="a" * 40,
                    )

    def test_invalid_commit_sha_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        for bad in ("main", "A" * 40, "f" * 39, "f" * 41):
            with self.subTest(bad=bad), self.assertRaisesRegex(ProjectStateAnchorError, "current_repository_commit_sha_invalid"):
                snapshot_project_state(
                    root,
                    stable_artifact=artifact.relative_to(root).as_posix(),
                    stable_checksum=checksum.relative_to(root).as_posix(),
                    current_repository_commit_sha=bad,
                )

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_symlink_in_scanned_tree_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        target = root / "target.txt"
        target.write_text("target", encoding="utf-8")
        os.symlink(target, root / "linked.txt")
        with self.assertRaisesRegex(ProjectStateAnchorError, "project_symlink_rejected:linked.txt"):
            self.snap(root, artifact, checksum)

    def test_runtime_directories_and_ds_store_are_ignored(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum)
        for dirname in ("__pycache__", ".git", ".pytest_cache", "node_modules"):
            path = root / dirname
            path.mkdir()
            (path / "noise.bin").write_bytes(b"noise")
        (root / ".DS_Store").write_bytes(b"noise")
        after = self.snap(root, artifact, checksum)
        self.assertEqual(before["tree_fingerprint_sha256"], after["tree_fingerprint_sha256"])

    def test_scan_limits_are_fail_closed(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        with self.assertRaisesRegex(ProjectStateAnchorError, "project_file_limit_exceeded"):
            self.snap(root, artifact, checksum, max_files=1)
        with self.assertRaisesRegex(ProjectStateAnchorError, "project_total_bytes_limit_exceeded"):
            self.snap(root, artifact, checksum, max_total_bytes=10)
        for bad in (0, True, -1):
            with self.subTest(max_files=bad), self.assertRaises(ProjectStateAnchorError):
                self.snap(root, artifact, checksum, max_files=bad)

    def test_tampered_snapshot_is_rejected_by_diff(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        snap = self.snap(root, artifact, checksum)
        tampered = json.loads(json.dumps(snap))
        tampered["file_count"] += 1
        with self.assertRaisesRegex(ProjectStateAnchorError, "snapshot_fingerprint_mismatch"):
            diff_project_states(snap, tampered)

    def test_diff_rejects_different_stable_baselines(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum)
        second_release = root / "releases" / "v0.94.0-p6"
        second_release.mkdir()
        second_artifact = second_release / "ZoeOS_v0.94.0-p6_stable_step.json"
        payload = {"schema": "zoeos.stable-maintenance-step.v1", "version": "0.94.0-p6", "repository": "kalitgirl/ZoeOS"}
        data = canonical(payload) + b"\n"
        second_artifact.write_bytes(data)
        second_checksum = second_release / "SHA256SUMS.txt"
        second_checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {second_artifact.name}\n", encoding="utf-8")
        after = self.snap(root, second_artifact, second_checksum)
        with self.assertRaisesRegex(ProjectStateAnchorError, "snapshot_stable_baseline_mismatch"):
            diff_project_states(before, after)

    def test_cli_emits_json_without_mutating_tree(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        module_path = Path(__file__).resolve().parents[1] / "zoeos_integration" / "project_state_anchor.py"
        before = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
        proc = subprocess.run(
            [
                sys.executable,
                str(module_path),
                "--project-root", str(root),
                "--stable-artifact", artifact.relative_to(root).as_posix(),
                "--stable-checksum", checksum.relative_to(root).as_posix(),
                "--current-commit", "b" * 40,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["current_repository_commit_sha"], "b" * 40)
        after = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_module_has_no_command_network_or_dynamic_import_authority(self):
        module_path = Path(__file__).resolve().parents[1] / "zoeos_integration" / "project_state_anchor.py"
        source = module_path.read_text(encoding="utf-8")
        for forbidden in ("subprocess", "socket", "requests", "urllib", "os.system", "exec(", "eval(", "__import__("):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
