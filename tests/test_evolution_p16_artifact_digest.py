from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "staging/ZoeOS_v0.94.0-p16_stable_step.json"


class P16ArtifactDigestTests(unittest.TestCase):
    def test_staged_artifact_is_valid_and_prints_exact_sha256(self):
        raw = STAGED.read_bytes()
        artifact = json.loads(raw)
        self.assertEqual(artifact["schema"], "zoeos.stable-maintenance-step.v1")
        self.assertEqual(artifact["version"], "0.94.0-p16")
        self.assertEqual(artifact["stable_base"]["version"], "0.94.0-p15")
        self.assertFalse(artifact["authority_added"])
        self.assertTrue(artifact["authority"])
        self.assertTrue(all(value is False for value in artifact["authority"].values()))
        print("P16_STAGED_ARTIFACT_SHA256=" + hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    unittest.main()
