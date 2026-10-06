"""Verify installer byte bounds, integrity checks and atomic model publication."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from Zoeanimation.install_comfyui import download_artifact


class ComfyUIInstallerDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.write_bytes(b"verified model")
        self.models = self.root / "models"
        self.artifact = {
            "relative_path": "loras/model.safetensors", "filename": "model.safetensors",
            "size_bytes": self.source.stat().st_size,
            "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(),
            "download_url": self.source.as_uri(),
        }

    def test_verified_download_is_reused_without_network(self):
        target = download_artifact(self.models, self.artifact)
        self.assertEqual(target.read_bytes(), self.source.read_bytes())
        self.source.unlink()
        self.assertEqual(download_artifact(self.models, self.artifact), target)

    def test_same_size_corrupted_existing_file_is_replaced(self):
        target = self.models / self.artifact["relative_path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"x" * self.artifact["size_bytes"])
        download_artifact(self.models, self.artifact)
        self.assertEqual(target.read_bytes(), self.source.read_bytes())

    def test_hash_mismatch_keeps_existing_file_and_removes_partial(self):
        target = self.models / self.artifact["relative_path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"old corrupted model")
        self.artifact["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            download_artifact(self.models, self.artifact)
        self.assertEqual(target.read_bytes(), b"old corrupted model")
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_oversized_download_is_rejected_without_publishing(self):
        self.artifact["size_bytes"] -= 1
        with self.assertRaisesRegex(ValueError, "exceeds recorded size"):
            download_artifact(self.models, self.artifact)
        self.assertEqual(list((self.models / "loras").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
