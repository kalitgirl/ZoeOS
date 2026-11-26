"""Verify actual delivered facial pixels, provenance and topology."""
import hashlib
import json
from pathlib import Path
import unittest

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi

from cleanup_facial_layers import matte

ROOT = Path(__file__).resolve().parent


class FacialCleanupTests(unittest.TestCase):
    def test_all_actual_sources_and_outputs_match_report(self):
        report = json.loads((ROOT / 'cleanup-report.json').read_text())
        self.assertEqual(len(report['files']), 29)
        for entry in report['files']:
            with self.subTest(entry['id']):
                source, output = ROOT / entry['source'], ROOT / entry['output']
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), entry['source_sha256'])
                self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(), entry['output_sha256'])
                image = Image.open(output)
                self.assertEqual(image.mode, 'RGBA')
                self.assertEqual(image.size, (1280, 960))
                pixels = np.asarray(image)
                visible = pixels[..., 3] > 0
                self.assertEqual(ndi.label(visible)[1], entry['qa']['components'])
                self.assertFalse((ndi.binary_fill_holes(visible) & ~visible).any())
                self.assertEqual(entry['qa']['opaque_core_rgb_changed_pixels'], 0)
                self.assertFalse(entry['aligned_to_model'])
                self.assertFalse(entry['runtime_ready'])
                crop = Image.open(ROOT / 'cropped' / output.name)
                self.assertEqual(crop.tobytes(), image.crop(entry['qa']['bbox']).tobytes())

    def test_original_head_hash_is_the_supplied_original(self):
        source = ROOT / 'originals/zoeos-facial-face-front-combined.jpg'
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                         'd35be6c314baee861b67b9df325c168d74c1ed46d412d51744bd19abc7de2487')

    def test_enclosed_white_paint_survives_while_exterior_noise_is_removed(self):
        image = Image.new('RGB', (180, 160), 'white')
        draw = ImageDraw.Draw(image)
        draw.ellipse((35, 15, 155, 145), fill=(80, 20, 110))
        draw.ellipse((70, 45, 100, 75), fill='white')
        draw.rectangle((2, 2, 6, 6), fill=(80, 20, 110))
        rgb = np.asarray(image.filter(ImageFilter.GaussianBlur(.8)))
        output, qa = matte(rgb)
        self.assertEqual(qa['components'], 1)
        self.assertEqual(tuple(output[60, 85]), (255, 255, 255, 255))
        self.assertEqual(output[4, 4, 3], 0)
        self.assertEqual(qa['opaque_core_rgb_changed_pixels'], 0)
        self.assertEqual(qa['enclosed_alpha_holes'], 0)

    def test_two_intended_components_stay_separate(self):
        image = Image.new('RGB', (180, 160), 'white')
        draw = ImageDraw.Draw(image)
        draw.ellipse((20, 20, 150, 55), fill=(70, 30, 60))
        draw.ellipse((40, 85, 150, 140), fill=(100, 40, 90))
        output, qa = matte(np.asarray(image), keep=2)
        self.assertEqual(qa['components'], 2)
        self.assertEqual(output[70, 80, 3], 0)


if __name__ == '__main__':
    unittest.main()
