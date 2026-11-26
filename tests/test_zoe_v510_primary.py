"""New Zoe source assets are in GitHub and can be reconstructed losslessly."""
from __future__ import annotations
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERIFY=ROOT/"scripts/verify_zoe_v510_artwork.py"

class PrimaryV510Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location("zoe_artwork",VERIFY)
        cls.m=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_original_owner_source_archive_bytes_and_all_pngs(self):
        records=self.m.verify()
        self.assertEqual(set(records),{
          "Zoe_Base_2D_Rig.zip",
          "Zoe_Rig_Reference_Atlas_v1.zip",
          "Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip"})
        self.assertEqual(records["Zoe_Base_2D_Rig.zip"]["members"],202)

    def test_v510_only_primary_with_retired_recovery(self):
        primary=json.loads((ROOT/"character/source_art/zoe-v510/PRIMARY_AVATAR.json").read_text())
        system=json.loads((ROOT/"ZOEOS_SYSTEM_MANIFEST.json").read_text())
        self.assertEqual(primary["version"],"5.10.00")
        self.assertEqual(system["interface"]["preferred_avatar_renderer"],"zoe_v510_source_art_canvas_primary")
        self.assertEqual(system["interface"]["primary_avatar_source"],primary["source_asset"])
        self.assertIn("painted-room-v0.4.2",primary["recovery_only_renderers"])
        self.assertEqual(primary["release_status"],"repository_change_not_independently_deployed")
        self.assertEqual(primary["voice_controller"],"unchanged")

    def test_original_layer_metadata_matches_canonical_private_pngs(self):
        source=ROOT/"character/source_art/zoe-v510"
        manifest=json.loads((source/"layer_manifest.json").read_text())
        bounds=json.loads((source/"render_bounds.json").read_text())
        self.assertEqual(len(manifest["layers"]),17)
        self.assertEqual(set(bounds["layers"]),{layer["id"] for layer in manifest["layers"]})
        for layer in manifest["layers"]:
            item=bounds["layers"][layer["id"]]
            image=source/"aligned"/Path(item["file"]).name
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(),item["sha256"])
            self.assertEqual(item["sha256"],layer["pngSha256"])
            x,y,w,h=item["rect"]
            self.assertTrue(0 <= x < x+w <= 700 and 0 <= y < y+h <= 1000)

    def test_restore_canonical_archives_without_overwriting(self):
        spec=importlib.util.spec_from_file_location("restore_zoe",ROOT/"scripts/restore_zoe_v510_source_archives.py")
        restore=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(restore)
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/"originals"
            restored=restore.reconstruct(output=output)
            self.assertEqual(len(restored),3)
            for path in restored:
                with zipfile.ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    if path.name == "Zoe_Base_2D_Rig.zip":
                        self.assertEqual(archive.read("Zoe_Base_2D_Rig/layer_manifest.json"),
                            (ROOT/"character/source_art/zoe-v510/layer_manifest.json").read_bytes())
            saved={path.name:path.read_bytes() for path in restored}
            with self.assertRaises(FileExistsError):
                restore.reconstruct(output=output)
            self.assertEqual(saved,{path.name:path.read_bytes() for path in restored})

    def test_restore_validates_every_archive_before_writing_any_output(self):
        spec=importlib.util.spec_from_file_location("restore_zoe",ROOT/"scripts/restore_zoe_v510_source_archives.py")
        restore=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(restore)
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"source"
            parts=source/"archives"
            parts.mkdir(parents=True)
            payload=b"original archive bytes"
            (parts/"first.zip.part000").write_bytes(payload)
            good={"name":"first.zip","size_bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest(),
                  "parts":[{"path":"character/source_art/zoe-v510/archives/first.zip.part000",
                            "size_bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest()}]}
            (parts/"second.zip.part000").write_bytes(payload)
            bad={**good,"name":"second.zip","sha256":"0"*64,
                 "parts":[{**good["parts"][0],"path":"character/source_art/zoe-v510/archives/second.zip.part000"}]}
            (source/"archive-manifest.json").write_text(json.dumps({"schema":"zoeos.v510-source-archive.v1","archives":[good,bad]}))
            output=Path(tmp)/"output"
            with self.assertRaisesRegex(ValueError,"integrity"):
                restore.reconstruct(directory=source,output=output)
            self.assertFalse(output.exists())

if __name__=="__main__":
    unittest.main()
