from __future__ import annotations

from pathlib import Path
import hashlib
import json
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.95.0"
ARTIFACT = RELEASE / "ZoeOS_v0.95.0_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class V0950ReleaseIntegritySmokeTests(unittest.TestCase):
    def test_release_artifact_checksum_and_bound_files(self):
        payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema"], "zoeos.stable-step.v1")
        self.assertEqual(payload["version"], "0.95.0")
        self.assertEqual(payload["stable_lineage_predecessor"], "0.94.0")
        self.assertEqual(
            payload["newest_verified_artifact_at_start"]["artifact_sha256"],
            "32665bd5cdea9f4c7a696edb1fe343fb30f33d4083299320050be3528a8b1fe0",
        )

        lines = CHECKSUMS.read_text(encoding="utf-8").splitlines()
        matches = [
            line.split()
            for line in lines
            if line.split()
            and line.split()[-1].lstrip("*")
            == "ZoeOS_v0.95.0_stable_step.json"
        ]
        self.assertEqual(len(matches), 1)
        expected_artifact_digest = matches[0][0].lower()
        self.assertRegex(expected_artifact_digest, HEX64)
        actual_artifact_digest = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
        self.assertEqual(actual_artifact_digest, expected_artifact_digest)

        for relative_path, expected_digest in sorted(
            payload["implementation_files_sha256"].items()
        ):
            path = ROOT / relative_path
            self.assertTrue(path.is_file(), relative_path)
            self.assertFalse(path.is_symlink(), relative_path)
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                expected_digest,
                relative_path,
            )

        authority = payload["self_development"]
        self.assertFalse(authority["execution_authority_added"])
        self.assertFalse(authority["repository_mutation_authority_added"])
        self.assertFalse(authority["network_authority_added"])


if __name__ == "__main__":
    unittest.main()
