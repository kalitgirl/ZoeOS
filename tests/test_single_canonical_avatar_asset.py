"""The primary Zoe avatar is v5.10; previously canonical SVG artwork is recovery-only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "zoeos_ui/assets"
INDEX = (ROOT / "zoeos_ui/web/index.html").read_text(encoding="utf-8")
RIG = (ROOT / "zoeos_ui/web/rig.js").read_text(encoding="utf-8")
SYSTEM = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
PRIMARY = json.loads((ROOT / "character/source_art/zoe-v510/PRIMARY_AVATAR.json").read_text(encoding="utf-8"))


class CanonicalAvatarTests(unittest.TestCase):
    def test_v510_is_only_configured_primary(self):
        interface = SYSTEM["interface"]
        self.assertEqual(interface["preferred_avatar_renderer"], "zoe_v510_source_art_canvas_primary")
        self.assertEqual(interface["primary_avatar_renderer"], interface["preferred_avatar_renderer"])
        self.assertEqual(interface["avatar_renderer"], interface["primary_avatar_renderer"])
        self.assertEqual(interface["primary_avatar_source"], PRIMARY["source_asset"])
        self.assertEqual(PRIMARY["version"], "5.10.00")
        source = ROOT / PRIMARY["source_asset"]
        self.assertTrue(source.is_file())
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), PRIMARY["source_sha256"])
        self.assertIn('<script src="/web/zoe-v510-primary.js"></script>', INDEX)

    def test_old_canonical_svg_is_retired_but_safe_recovery_remains(self):
        legacy = ASSETS / "zoe_body.svg"
        self.assertTrue(legacy.is_file(), "Retain fallback until the new rig is verified")
        self.assertIn("legacy-mesh-from-zoe_body.svg", PRIMARY["recovery_only_renderers"])
        self.assertIn("painted-room-v0.4.2", PRIMARY["recovery_only_renderers"])
        self.assertEqual(SYSTEM["interface"]["avatar_retirement_policy"],
                         "legacy renderers retained for fallback, not selectable")
        self.assertIn("/assets/zoe_body.svg", RIG)
        self.assertFalse((ASSETS / "zoe_right_arm.svg").exists())
        self.assertFalse((ASSETS / "zoe_canonical.svg").exists())

    def test_no_avatar_picker_is_present(self):
        lowered = INDEX.lower()
        for phrase in ("avatar picker", "avatar selector", "choose avatar"):
            self.assertNotIn(phrase, lowered)


if __name__ == "__main__":
    unittest.main()
