import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from extract_zoe_directional_feet import FEET, SOURCE, extract, git_blob, run, white_matte


class FootExtractionTests(unittest.TestCase):
    def test_white_background_and_opaque_colour(self):
        image = Image.new('RGB', (2, 1), 'white')
        image.putpixel((1, 0), (237, 165, 145))
        result = white_matte(image)
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(result.getpixel((1, 0)), (237, 165, 145, 255))

    def test_crops_remain_separate_and_landmarks_local(self):
        image = Image.new('RGB', (960, 1280), 'white')
        draw = ImageDraw.Draw(image)
        draw.rectangle((310, 1150, 429, 1220), fill=(237, 165, 145))
        draw.rectangle((470, 1150, 570, 1225), fill=(200, 130, 110))
        left, lm = extract(image, 'screen_left')
        right, rm = extract(image, 'screen_right')
        self.assertEqual(left.size, (150, 125))
        self.assertEqual(right.size, (140, 115))
        self.assertEqual(lm['ankle'], [105, 26])
        self.assertEqual(rm['ankle'], [90, 25])
        self.assertLess(lm['toe'][0], lm['heel'][0])
        self.assertLess(rm['toe'][0], rm['heel'][0])
        self.assertFalse(lm['activation_ready'])
        self.assertNotIn((200, 130, 110, 255), list(left.getdata()))
        self.assertNotIn((237, 165, 145, 255), list(right.getdata()))
        self.assertLessEqual(FEET['screen_left'][0][2], FEET['screen_right'][0][0])

    def test_bad_dimensions_unknown_foot_and_empty_crop(self):
        with self.assertRaises(ValueError):
            extract(Image.new('RGB', (1, 1)), 'screen_left')
        with self.assertRaises(ValueError):
            extract(Image.new('RGB', (960, 1280), 'white'), 'profile_left')
        with self.assertRaises(ValueError):
            extract(Image.new('RGB', (960, 1280), 'white'), 'screen_right')

    def test_wrong_source_hash_blocks_output(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            source = repo / SOURCE
            source.parent.mkdir(parents=True)
            source.write_bytes(b'not canonical')
            with self.assertRaisesRegex(ValueError, 'reference_blob_mismatch'):
                run(repo, repo / 'draft')
            self.assertFalse((repo / 'draft').exists())
        self.assertEqual(git_blob(b''), 'e69de29bb2d1d6434b8b29ae775ad8c2e48c5391')


if __name__ == '__main__':
    unittest.main()
