"""Regression checks for the standalone Zoe v5.10 PNGs committed beside her primary renderer."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
ART_DIR = ROOT / "zoeos_ui/assets/source/zoe-v510"
MAIN = ROOT / "zoeos_ui/assets/zoe-v510-primary.html"


class V510PublishedSpriteTests(unittest.TestCase):
    def test_all_committed_layers_are_exact_source_renderer_bytes(self):
        html = MAIN.read_text(encoding="utf-8")
        self.assertEqual(html.count("const layers="), 1)
        encoded = html.split("const layers=", 1)[1].split(";\n", 1)[0]
        embedded = json.loads(encoded)
        manifest = json.loads((ART_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["primary_avatar"], "zoe-v510")
        self.assertEqual(manifest["source"], str(MAIN.relative_to(ROOT)))
        self.assertEqual(manifest["canvas"], {"width": 700, "height": 1000})
        self.assertEqual(len(embedded), 17)
        self.assertEqual(len(manifest["layers"]), len(embedded))
        self.assertEqual(len(list(ART_DIR.glob("layer_*.png"))), len(embedded))
        seen = set()
        for sprite, row in zip(embedded, manifest["layers"]):
            with self.subTest(layer=sprite["name"]):
                name = Path(sprite["src"]).name
                self.assertNotIn(name, seen)
                seen.add(name)
                self.assertEqual(Path(row["path"]).name, name)
                self.assertEqual(row["path"], f"zoeos_ui/assets/source/zoe-v510/{name}")
                self.assertEqual(row["name"], sprite["name"])
                self.assertEqual((row["x"], row["y"], row["width"], row["height"]),
                                 (sprite["x"], sprite["y"], sprite["w"], sprite["h"]))
                self.assertGreaterEqual(row["x"], 0)
                self.assertGreaterEqual(row["y"], 0)
                self.assertLessEqual(row["x"] + row["width"], 700)
                self.assertLessEqual(row["y"] + row["height"], 1000)
                uri = sprite["data"]
                self.assertTrue(uri.startswith("data:image/png;base64,"))
                original = base64.b64decode(uri.split(",", 1)[1], validate=True)
                self.assertEqual(original[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", original[16:24]),
                                 (row["width"], row["height"]))
                self.assertEqual((ART_DIR / name).read_bytes(), original,
                                 f"{name}: standalone PNG differs from primary Zoe renderer")


if __name__ == "__main__":
    unittest.main()
