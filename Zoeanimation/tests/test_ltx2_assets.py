import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from Zoeanimation.adapters.ltx2.assets import Asset, AssetRegistry
from Zoeanimation.adapters.ltx2.manifest import load_manifest, verify_character_rig

class AssetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.payload = b"synthetic test asset"
        self.digest = hashlib.sha256(self.payload).hexdigest()
        for name in ("character.bin", "rig.bin"):
            (self.root / name).write_bytes(self.payload)
        self.character = Asset("zoe-test", "character", "character.bin", self.digest)
        self.rig = Asset("rig-test", "rig", "rig.bin", self.digest, "zoe-test")

    def registry(self):
        return AssetRegistry(self.root, [self.character, self.rig])

    def manifest(self, rows, version=1):
        path = self.root / "manifest.json"
        path.write_text(json.dumps({"version": version, "assets": [vars(a) for a in rows]}))
        return load_manifest(self.root, path)

    def test_valid_pair(self):
        registry = self.manifest([self.character, self.rig])
        self.assertEqual(verify_character_rig(registry, "zoe-test", "rig-test"),
                         (self.root / "character.bin", self.root / "rig.bin"))

    def test_changed_content(self):
        (self.root / "rig.bin").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.registry().verify("rig-test", "rig")

    def test_wrong_character(self):
        with self.assertRaises(ValueError):
            self.registry().verify("rig-test", "rig", "other")

    def test_wrong_kind(self):
        with self.assertRaises(ValueError):
            self.registry().verify("rig-test", "audio")

    def test_duplicate_id(self):
        with self.assertRaises(ValueError):
            AssetRegistry(self.root, [self.character, self.character])

    def test_unknown_character(self):
        with self.assertRaises(ValueError):
            self.manifest([self.rig])

    def test_unbound_rig(self):
        with self.assertRaises(ValueError):
            self.manifest([Asset("rig", "rig", "rig.bin", self.digest)])

    def test_boolean_version(self):
        with self.assertRaises(ValueError):
            self.manifest([self.character], True)

    def test_absolute_path(self):
        asset = Asset("bad", "image", str(self.root / "rig.bin"), self.digest)
        with self.assertRaises(ValueError):
            AssetRegistry(self.root, [asset]).verify("bad", "image")

    def test_symlink_escape(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / "outside.bin"
            target.write_bytes(self.payload)
            (self.root / "escape.bin").symlink_to(target)
            asset = Asset("bad", "image", "escape.bin", self.digest)
            with self.assertRaises(ValueError):
                AssetRegistry(self.root, [asset]).verify("bad", "image")

if __name__ == "__main__":
    unittest.main()
