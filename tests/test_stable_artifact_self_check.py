from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "scripts" / "verify_stable_artifact.py"
BASELINE = ROOT / "releases" / "v0.31.1" / "ZoeOS_v0.31.1_stable_step.json"
BASELINE_SUMS = ROOT / "releases" / "v0.31.1" / "SHA256SUMS.txt"
BASELINE_SHA256 = "b621dd6015a734efc961bc874b00be89c58b7da6875cc9bbc90d5b0ce01a5713"


def run_verify(artifact: Path, checksum: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VERIFY), str(artifact), str(checksum), "--json"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


class StableArtifactSelfCheckTests(unittest.TestCase):
    def test_known_verified_baseline_passes_without_mutation(self) -> None:
        artifact_before = BASELINE.read_bytes()
        sums_before = BASELINE_SUMS.read_bytes()

        completed = run_verify(BASELINE, BASELINE_SUMS)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertTrue(payload["verified"])
        self.assertEqual(payload["actual_sha256"], BASELINE_SHA256)
        self.assertEqual(payload["expected_sha256"], BASELINE_SHA256)
        self.assertEqual(BASELINE.read_bytes(), artifact_before)
        self.assertEqual(BASELINE_SUMS.read_bytes(), sums_before)

    def test_tampered_artifact_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / "artifact.json"
            checksum = root / "SHA256SUMS.txt"
            artifact.write_bytes(b"known-good\n")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            checksum.write_text(f"{digest}  {artifact.name}\n", encoding="utf-8")
            artifact.write_bytes(b"tampered\n")

            completed = run_verify(artifact, checksum)

            self.assertEqual(completed.returncode, 1)
            self.assertFalse(json.loads(completed.stdout)["verified"])

    def test_malformed_checksum_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / "artifact.bin"
            checksum = root / "SHA256SUMS.txt"
            artifact.write_bytes(b"x")
            checksum.write_text("not-a-digest  artifact.bin\n", encoding="utf-8")

            completed = run_verify(artifact, checksum)

            self.assertEqual(completed.returncode, 2)
            self.assertIn("64 hexadecimal", json.loads(completed.stdout)["error"])

    def test_checksum_filename_must_match_chosen_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / "artifact.bin"
            checksum = root / "SHA256SUMS.txt"
            artifact.write_bytes(b"x")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            checksum.write_text(f"{digest}  other.bin\n", encoding="utf-8")

            completed = run_verify(artifact, checksum)

            self.assertEqual(completed.returncode, 2)
            self.assertIn("does not match", json.loads(completed.stdout)["error"])

    def test_missing_input_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            completed = run_verify(root / "missing.bin", root / "missing.sha256")

            self.assertEqual(completed.returncode, 2)
            self.assertIn("not found", json.loads(completed.stdout)["error"])

    def test_symlink_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "target.bin"
            link = root / "artifact.bin"
            checksum = root / "SHA256SUMS.txt"
            target.write_bytes(b"x")
            try:
                link.symlink_to(target.name)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this platform")
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            checksum.write_text(f"{digest}  {link.name}\n", encoding="utf-8")

            completed = run_verify(link, checksum)

            self.assertEqual(completed.returncode, 2)
            self.assertIn("symlink", json.loads(completed.stdout)["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
