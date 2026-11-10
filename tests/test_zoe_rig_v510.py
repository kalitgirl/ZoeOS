"""V5.10 is an optional diagnostic source, never the active ZoeOS avatar."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "scripts" / "import_zoe_rig_v510.py"

class V510DiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("zoe_v510", FILE)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_exact_release_pins_and_shared_sprites(self):
        self.assertEqual(self.m.VERSION, "5.10.00")
        for value in (self.m.ZIP_HASH,self.m.ORIGINAL_HTML_HASH,
                      self.m.FIXED_HTML_HASH,self.m.SOURCE_HASH,self.m.SPRITE_FINGERPRINT):
            self.assertEqual(len(value), 64)
        self.assertNotEqual(self.m.ORIGINAL_HTML_HASH,self.m.FIXED_HTML_HASH)
        self.assertTrue(self.m.TARGET.as_posix().endswith("zoeos_ui/assets/experimental/zoe-rig-v510"))

    def test_bad_input_is_rejected_without_creating_assets(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            archive = root / "forged.zip"
            archive.write_bytes(b"unapproved")
            destination = root / "output"
            with self.assertRaisesRegex(ValueError, "v510_archive_checksum"):
                self.m.install(archive, destination)
            self.assertFalse(destination.exists())

    def test_diagnostics_require_separate_sandbox(self):
        page = (ROOT/"zoeos_ui/web/zoe-rig-v510-diagnostics.html").read_text()
        self.assertIn('sandbox="allow-scripts"', page)
        self.assertNotIn("allow-same-origin", page)
        self.assertIn("experimental_diagnostic_only", page)
        self.assertIn("staged_html_sha256", page)
        self.assertNotIn("ZoeMotionRig.set",page)
        # No production renderer is changed or promoted by this diagnostic.
        assert "zoe-rig-v510" not in (ROOT/"zoeos_ui/web/rig.js").read_text()

if __name__ == "__main__":
    unittest.main()
