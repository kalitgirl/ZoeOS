import sys
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from align_zoe_directional_feet import align


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.sprite = Image.new('RGBA', (100, 80))
        d = ImageDraw.Draw(self.sprite)
        d.rectangle((40, 10, 60, 55), fill=(230, 160, 140, 255))
        d.rectangle((5, 50, 60, 65), fill=(230, 160, 140, 255))
        self.args = (self.sprite, (50, 20), (300, 890), 20, 10)

    def test_ankle_mapping(self):
        result, meta = align(*self.args)
        self.assertEqual(result.size, (700, 1000))
        self.assertEqual(meta['ankle'], [300, 890])
        self.assertLessEqual(meta['ankle_error_px'], .71)
        self.assertFalse(meta['activation_ready'])

    def test_toes_not_mirrored(self):
        result, meta = align(*self.args)
        self.assertFalse(meta['mirrored'])
        self.assertLess(result.getbbox()[0], 300)
        self.assertEqual(meta['scale'], [.5, .5])

    def test_transparency_and_source_preserved(self):
        original = self.sprite.tobytes()
        result, _ = align(*self.args)
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(self.sprite.tobytes(), original)

    def test_rejects_clipping_and_bad_scale(self):
        with self.assertRaises(ValueError):
            align(self.sprite, (50, 20), (0, 0), 20, 10)
        with self.assertRaises(ValueError):
            align(self.sprite, (50, 20), (300, 890), 0, 10)
        with self.assertRaises(ValueError):
            align(self.sprite, (100, 20), (300, 890), 20, 10)


if __name__ == '__main__':
    unittest.main()
