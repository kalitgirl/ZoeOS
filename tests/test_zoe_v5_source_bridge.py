"""Source bridge contract tests. Real user archives are not bundled with GitHub."""
from __future__ import annotations
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/import_zoe_v5_source_assets.py"

class SourceBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("source_bridge", SCRIPT)
        cls.importer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.importer)

    def test_original_source_hashes_pinned(self):
        self.assertEqual(len(self.importer.BASE_SHA), 64)
        self.assertEqual(len(self.importer.ATLAS_SHA), 64)
        self.assertNotEqual(self.importer.BASE_SHA, self.importer.ATLAS_SHA)
        self.assertEqual(self.importer.TARGET.parent.name, "authoring_sources")
        self.assertNotIn("zoeos_ui/assets", str(self.importer.TARGET))

    def test_unrecognised_sources_do_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fake = root / "not-source.zip"
            fake.write_bytes(b"not the user's archive")
            destination = root / "target"
            with self.assertRaisesRegex(ValueError, "source_zip_digest_mismatch"):
                self.importer.import_sources(fake, fake, destination)
            self.assertFalse(destination.exists())

    def test_existing_import_is_immutable(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            destination = root / "target"
            destination.mkdir()
            fake = root / "not-source.zip"
            fake.write_bytes(b"incorrect")
            with self.assertRaisesRegex(ValueError, "source_zip_digest_mismatch"):
                self.importer.import_sources(fake, fake, destination)
            self.assertTrue(destination.is_dir())

if __name__ == "__main__":
    unittest.main()
