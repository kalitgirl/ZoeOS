"""Boundary checks for Zoe Rig v5.00.00 experimental import.

These tests intentionally do not claim browser rendering or avatar activation.
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPORT = ROOT / "scripts" / "import_zoe_rig_v5.py"


class ZoeRigV5ImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("zoe_v5_import", IMPORT)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_pinned_version_and_checkpoint_hash(self):
        self.assertEqual(self.module.VERSION, "5.00.00")
        self.assertEqual(self.module.EXPECTED_SHA256, "92e7895d87ef4fc0952f3c709e663df7d7ef502393e0489150315a609c31ccf5")
        self.assertIn("source_v3.70.00.zip", self.module.SOURCE_FILE)

    def test_importer_fixes_only_known_unbound_angles_reference(self):
        source = b"function adaptiveJointFactor(){return Number(angles[key]||0);}"
        fixed = self.module.repair_preview(source, self.module.digest(source))
        self.assertIn(b"Number(vals[key]||0)", fixed)
        self.assertNotIn(b"Number(angles[key]||0)", fixed)
        with self.assertRaisesRegex(ValueError, "original preview bytes"):
            self.module.repair_preview(source, "0" * 64)
        with self.assertRaisesRegex(ValueError, "not found exactly once"):
            self.module.repair_preview(b"no bug here", self.module.digest(b"no bug here"))

    def test_v5_receiver_is_provenance_pinned_and_parent_only(self):
        self.assertEqual(len(self.module.PRE_BRIDGE_SHA256), 64)
        self.assertIn(b"event.source !== window.parent", self.module.BRIDGE_SCRIPT)
        self.assertIn(b"zoe-v5-review-pose", self.module.BRIDGE_SCRIPT)
        with self.assertRaisesRegex(ValueError, "controller bridge refused"):
            self.module.attach_review_bridge(b"untrusted changed html")

    def test_unknown_archive_does_not_create_runtime_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            fake = folder / "fake.zip"
            fake.write_bytes(b"not a rig")
            destination = folder / "assets"
            with self.assertRaisesRegex(ValueError, "digest"):
                self.module.unpack(fake, destination)
            self.assertFalse(destination.exists())

    def test_review_page_isolated_and_not_default_avatar(self):
        review = (ROOT / "zoeos_ui" / "web" / "zoe-rig-v5-review.html").read_text(encoding="utf-8")
        self.assertIn('sandbox="allow-scripts"', review)
        self.assertNotIn("allow-same-origin", review)
        self.assertIn("experimental", review)
        active = (ROOT / "zoeos_ui" / "web" / "rig.js").read_text(encoding="utf-8")
        self.assertNotIn("zoe-rig-v5", active)


if __name__ == "__main__":
    unittest.main()
