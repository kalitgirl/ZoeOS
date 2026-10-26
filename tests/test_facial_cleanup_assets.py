"""Validate the delivered facial-only artifacts without optional image libraries."""
import hashlib
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'zoeos_ui/assets/live2d/zoe/facial-cleanup'


class FacialCleanupAssetTests(unittest.TestCase):
    def test_inventory_binds_every_delivered_file(self):
        manifest = json.loads((ASSETS / 'bundle-manifest.json').read_text())
        self.assertEqual(manifest['source_images'], 29)
        self.assertEqual(manifest['head_pixel_layers'], 6)
        self.assertFalse(manifest['activation_ready'])
        self.assertFalse(manifest['body_processed'])
        for name, entry in manifest['files'].items():
            with self.subTest(name):
                self.assertNotIn('..', Path(name).parts)
                self.assertFalse(Path(name).is_absolute())
                data = (ASSETS / name).read_bytes()
                self.assertEqual(len(data), entry['bytes'])
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry['sha256'])

    def test_original_facial_sources_match_canonical_approved_bytes(self):
        sources = list((ASSETS / 'originals').glob('*.jpg'))
        self.assertEqual(len(sources), 29)
        for source in sources:
            self.assertTrue(source.name.startswith('zoeos-facial-'))
            self.assertEqual(source.read_bytes(), (ROOT / 'zoeos_ui/assets/approved' / source.name).read_bytes())

    def test_all_source_mattes_keep_the_full_canvas_and_pending_bindings(self):
        report = json.loads((ASSETS / 'cleanup-report.json').read_text())
        self.assertEqual(len(report['files']), 29)
        for entry in report['files']:
            data = (ASSETS / entry['output']).read_bytes()
            self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack('>II', data[16:24]), (1280, 960))
            self.assertEqual(data[25], 6, 'Actual PNG must have RGBA samples')
            self.assertEqual(entry['qa']['opaque_core_rgb_changed_pixels'], 0)
            self.assertEqual(entry['qa']['enclosed_alpha_holes'], 0)
            self.assertFalse(entry['aligned_to_model'])
            self.assertFalse(entry['runtime_ready'])

    def test_psd_contains_six_actual_pixel_layers_and_recorded_reconstruction(self):
        data = (ASSETS / 'head-layers/ZoeOS_Facial_Head_Layers.psd').read_bytes()
        self.assertEqual(data[:6], b'8BPS\x00\x01')
        position = 26
        for _ in range(2):
            length = struct.unpack_from('>I', data, position)[0]
            position += 4 + length
        section_length, layer_info_length = struct.unpack_from('>II', data, position)
        self.assertGreater(section_length, 1000)
        self.assertGreater(layer_info_length, 1000)
        self.assertEqual(abs(struct.unpack_from('>h', data, position + 8)[0]), 6)
        report = json.loads((ASSETS / 'head_layers_report.json').read_text())
        self.assertEqual(hashlib.sha256(data).hexdigest(), report['psd_sha256'])
        self.assertEqual(report['neutral_changed_rgba_pixels'], 0)
        self.assertEqual(report['psd_layers_neutral_changed_rgba_pixels'], 0)
        self.assertFalse(report['activation_ready'])
        self.assertFalse(report['facial_keyforms_authored'])

if __name__ == '__main__':
    unittest.main()
