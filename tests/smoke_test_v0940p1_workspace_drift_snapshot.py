from __future__ import annotations

from pathlib import Path
import hashlib
import json
import tempfile
import unittest
from unittest import mock

from zoeos_integration.workspace_drift_snapshot import (
    WorkspaceDriftSnapshotError,
    inspect_bound_workspace,
    snapshot_workspace_against_stable,
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class WorkspaceDriftSnapshotSmokeTests(unittest.TestCase):
    def test_clean_bound_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "core.py").write_bytes(b"stable\n")
            evidence = inspect_bound_workspace(
                root, {"core.py": digest(b"stable\n")}
            )
            self.assertEqual(evidence["drift_file_count"], 0)
            self.assertEqual(evidence["matched_file_count"], 1)

    def test_digest_drift_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "core.py").write_bytes(b"changed\n")
            evidence = inspect_bound_workspace(
                root, {"core.py": digest(b"stable\n")}
            )
            self.assertEqual(evidence["drift_file_count"], 1)
            self.assertEqual(evidence["drift"][0]["status"], "digest_mismatch")

    def test_missing_file_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            evidence = inspect_bound_workspace(
                root, {"missing.py": digest(b"stable\n")}
            )
            self.assertEqual(evidence["drift"][0]["status"], "missing")
            self.assertIsNone(evidence["drift"][0]["actual_sha256"])

    def test_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(
                WorkspaceDriftSnapshotError, "traversal_rejected"
            ):
                inspect_bound_workspace(
                    temp, {"../escape.py": digest(b"x")}
                )

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "target.py"
            target.write_bytes(b"stable\n")
            link = root / "link.py"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaisesRegex(
                WorkspaceDriftSnapshotError, "symlink_rejected"
            ):
                inspect_bound_workspace(
                    root, {"link.py": digest(b"stable\n")}
                )

    def test_evidence_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.py").write_bytes(b"a")
            (root / "b.py").write_bytes(b"b")
            bindings = {"b.py": digest(b"b"), "a.py": digest(b"a")}
            first = inspect_bound_workspace(root, bindings)
            second = inspect_bound_workspace(root, dict(reversed(list(bindings.items()))))
            self.assertEqual(first, second)

    def test_full_snapshot_emits_safe_action_and_no_authority(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "core.py").write_bytes(b"stable\n")
            release = root / "releases" / "v1.0.0"
            release.mkdir(parents=True)
            artifact = release / "ZoeOS_v1.0.0_stable_step.json"
            artifact.write_text(
                json.dumps(
                    {
                        "schema": "zoeos.stable-step.v1",
                        "version": "1.0.0",
                        "implementation_files_sha256": {
                            "core.py": digest(b"stable\n")
                        },
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n",
                encoding="utf-8",
            )
            baseline = {
                "latest_stable_version": "1.0.0",
                "latest_stable_artifact": "releases/v1.0.0/ZoeOS_v1.0.0_stable_step.json",
                "artifact_sha256": digest(artifact.read_bytes()),
                "fingerprint_sha256": "a" * 64,
                "stable_lineage": {"fingerprint_sha256": "b" * 64},
                "current_repository_commit_sha": None,
            }
            with mock.patch(
                "zoeos_integration.workspace_drift_snapshot.resolve_verified_stable_baseline",
                return_value=baseline,
            ):
                snapshot = snapshot_workspace_against_stable(root)
            self.assertEqual(snapshot["state"], "clean")
            self.assertEqual(snapshot["next_safe_action"], "prepare_narrow_candidate")
            self.assertTrue(
                all(
                    value is False
                    for key, value in snapshot["authority"].items()
                    if key.startswith("may_")
                )
            )


if __name__ == "__main__":
    unittest.main()
