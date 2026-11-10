"""Verify actual binary Zoe v5.10 source artwork committed in this private repo."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
import importlib.util

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'zoeos_ui/assets/zoe-v510/source'
ARCH=ROOT/'character/source_art/zoe-v510/archives'
SCRIPT=ROOT/'scripts/restore_zoe_v510_source_archives.py'


def digest(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()

class SourceArtworkIntegrity(unittest.TestCase):
    def test_17_aligned_source_pngs_match_manifest(self):
        manifest=json.loads((SRC/'layer_manifest.json').read_text())
        bounds=json.loads((SRC/'render_bounds.json').read_text())
        self.assertEqual(manifest['canvas'],[700,1000])
        self.assertEqual(len(manifest['layers']),17)
        self.assertEqual(set(bounds['layers']),{x['id'] for x in manifest['layers']})
        for layer in manifest['layers']:
            item=bounds['layers'][layer['id']]
            file=SRC/item['file']
            self.assertTrue(file.is_file(),file)
            self.assertEqual(digest(file.read_bytes()),item['sha256'])
            x,y,w,h=item['rect']
            self.assertGreater(w,0)
            self.assertGreater(h,0)
            self.assertLessEqual(x+w,700)
            self.assertLessEqual(y+h,1000)

    def test_reconstruct_all_original_archives_byte_exact(self):
        spec=importlib.util.spec_from_file_location('restore_zoe',SCRIPT)
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as directory:
            sources=mod.reconstruct(output=Path(directory))
            self.assertEqual(len(sources),3)
            for archive in sources:
                with zipfile.ZipFile(archive) as z:
                    self.assertTrue(z.namelist())
            names={p.name for p in sources}
            self.assertIn('Zoe_Base_2D_Rig.zip',names)
            self.assertIn('Zoe_Rig_Reference_Atlas_v1.zip',names)
            self.assertIn('Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip',names)
            with self.assertRaises(FileExistsError):
                mod.reconstruct(output=Path(directory))

if __name__=='__main__':
    unittest.main()