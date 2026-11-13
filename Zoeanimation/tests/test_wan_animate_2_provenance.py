"""Offline tests for render evidence and content fingerprints."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from Zoeanimation.adapters.wan_animate_2.provenance import capture_sources, fingerprint_file


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.image = self.root / "zoe.png"
        self.video = self.root / "motion.mp4"
        self.image.write_bytes(b"canonical artwork fixture")
        self.video.write_bytes(b"driving motion fixture")

    def test_hash_matches_bytes_and_length(self):
        value = self.image.read_bytes()
        self.assertEqual(fingerprint_file(self.image), {
            "sha256": hashlib.sha256(value).hexdigest(), "size_bytes": len(value),
        })

    def test_source_change_is_detectable(self):
        before = capture_sources(self.image, self.video)
        self.image.write_bytes(b"different artwork")
        after = capture_sources(self.image, self.video)
        self.assertNotEqual(before["reference_image"], after["reference_image"])
        self.assertEqual(before["driving_video"], after["driving_video"])

    def test_missing_file_fails(self):
        with self.assertRaises(FileNotFoundError):
            fingerprint_file(self.root / "missing.mp4")

    def test_multiblock_hash(self):
        value = b"a" * (1024 * 1024 + 13)
        self.video.write_bytes(value)
        self.assertEqual(fingerprint_file(self.video)["sha256"], hashlib.sha256(value).hexdigest())


if __name__ == "__main__":
    unittest.main()
