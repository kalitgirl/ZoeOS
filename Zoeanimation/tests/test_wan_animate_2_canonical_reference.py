"""Canonical artwork selection tests; no model or GPU required."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2 import canonical_reference as canonical


class CanonicalReferenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.reference = self.root / canonical.ARTWORK
        self.reference.parent.mkdir(parents=True)
        self.content = b"pinned test artwork"
        self.reference.write_bytes(self.content)
        self.manifest = self.root / canonical.PRIMARY_MANIFEST
        self.metadata = {
            "schema": "zoeos.primary-avatar.v1",
            "identity": "Zoe",
            "version": "5.10.00",
            "source_art_dir": canonical.ARTWORK.parent.as_posix(),
            "source_asset": "zoeos_ui/assets/zoe-v510-primary.html",
        }
        self.manifest.write_text(json.dumps(self.metadata))
        digest = hashlib.sha256(self.content).hexdigest()
        for name, value in (("ARTWORK_SHA256", digest), ("ARTWORK_BYTES", len(self.content))):
            mock = patch.object(canonical, name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_pinned_reference_resolves_without_approving_likeness(self):
        path, report = canonical.resolve_canonical_reference(self.root)
        self.assertEqual(path, self.reference)
        self.assertEqual(report["version"], "5.10.00")
        self.assertFalse(report["visual_identity_verified"])
        self.assertEqual(report["reference_fingerprint"]["sha256"], hashlib.sha256(self.content).hexdigest())

    def test_substituted_artwork_rejected(self):
        self.reference.write_bytes(b"different artwork")
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            canonical.resolve_canonical_reference(self.root)

    def test_outdated_manifest_rejected(self):
        self.metadata["version"] = "5.00.00"
        self.manifest.write_text(json.dumps(self.metadata))
        with self.assertRaisesRegex(ValueError, "manifest does not match"):
            canonical.resolve_canonical_reference(self.root)

    def test_missing_reference_rejected(self):
        self.reference.unlink()
        with self.assertRaises(FileNotFoundError):
            canonical.resolve_canonical_reference(self.root)

    def test_external_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as external:
            outside = Path(external) / "other.png"
            outside.write_bytes(self.content)
            self.reference.unlink()
            self.reference.symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "inside the repository"):
                canonical.resolve_canonical_reference(self.root)


if __name__ == "__main__":
    unittest.main()
