"""Standalone regression entrypoint selected by the versioned runtime smoke glob."""
from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import smoke_test_v0940p9_safe_step_preparation as fixtures


class PreparationVerifierTests(unittest.TestCase):
    def test_public_verifier_reconstructs_a_pinned_packet(self):
        module_name = "zoeos_integration.safe_step_preparation_verifier"
        self.assertIsNotNone(importlib.util.find_spec(module_name), "Pinned packet verifier is not implemented")
        verifier = importlib.import_module(module_name)
        fixture = fixtures.SafeStepPreparationTests()
        temp, root, artifact, checksum = fixture.make_root()
        self.addCleanup(temp.cleanup)
        anchor = fixture.snap(root, artifact, checksum, "a" * 40)
        packet = fixture.prepare(anchor, anchor)
        verified = verifier.verify_safe_step_preparation(
            packet, anchor, anchor,
            expected_preparation_fingerprint=packet["fingerprint_sha256"],
            expected_previous_fingerprint=anchor["fingerprint_sha256"],
            expected_current_fingerprint=anchor["fingerprint_sha256"],
        )
        self.assertEqual(verified, packet)
        self.assertIsNot(verified, packet)
        self.assertIs(verified["authority"]["may_execute_commands"], False)


if __name__ == "__main__":
    unittest.main()
