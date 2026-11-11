"""New Zoe source assets are in GitHub and can be reconstructed losslessly."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import unittest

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

if __name__=="__main__":
    unittest.main()
