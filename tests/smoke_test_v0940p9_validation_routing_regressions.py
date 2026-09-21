from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from zoeos_integration.project_state_anchor import snapshot_project_state
from zoeos_integration.safe_step_preparation import prepare_safe_step


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class ValidationRoutingRegressionTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        release = root / "releases" / "v0.94.0-p8"
        release.mkdir(parents=True)
        artifact = release / "ZoeOS_v0.94.0-p8_stable_step.json"
        data = canonical({
            "schema": "zoeos.stable-maintenance-step.v1",
            "version": "0.94.0-p8",
            "repository": "kalitgirl/ZoeOS",
        }) + b"\n"
        artifact.write_bytes(data)
        checksum = release / "SHA256SUMS.txt"
        checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n", encoding="utf-8")
        (root / "tests").mkdir()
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

    def test_removed_test_support_file_uses_owning_suite(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        support_dir = root / "tests" / "browser"
        support_dir.mkdir(parents=True)
        support = support_dir / "README.md"
        support.write_text("browser test notes\n", encoding="utf-8")
        before = self.snap(root, artifact, checksum, "a" * 40)
        support.unlink()
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        relative = "tests/browser/README.md"
        self.assertIn(
            f"run owning test suite for changed test support file: {relative}",
            packet["required_validation"],
        )
        self.assertNotIn(
            f"review removed test and confirm replacement or retained coverage: {relative}",
            packet["required_validation"],
        )

    def test_repository_declared_http_test_python_is_runnable(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        before = self.snap(root, artifact, checksum, "a" * 40)
        test_path = root / "tests" / "http_test_painted_room.py"
        test_path.write_text("assert True\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        relative = "tests/http_test_painted_room.py"
        self.assertIn(
            f"execute changed test with repository-declared runner: {relative}",
            packet["required_validation"],
        )

    def test_other_source_change_requires_owning_validation(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        module = root / "modules" / "ZoeCode" / "v1.0.0" / "zoeos_integration" / "coding"
        module.mkdir(parents=True)
        before = self.snap(root, artifact, checksum, "a" * 40)
        source = module / "execution.py"
        source.write_text("VALUE = 1\n", encoding="utf-8")
        after = self.snap(root, artifact, checksum, "b" * 40)
        packet = self.prepare(before, after)
        relative = "modules/ZoeCode/v1.0.0/zoeos_integration/coding/execution.py"
        self.assertIn(relative, packet["change_categories"]["other_source"])
        self.assertIn(
            f"run owning compile/test suite for changed source path: {relative}",
            packet["required_validation"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
