"""Test the isolated head-roll preview on Zoe's actual pinned sprite artwork."""
import hashlib
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

from Zoeanimation.adapters.wan_animate_2 import head_preview as head


class HeadPreviewTests(unittest.TestCase):
    def test_roll_cycle_and_bound(self):
        self.assertEqual(head.head_roll(0), 0)
        self.assertEqual(head.head_roll(20), 4)
        self.assertEqual(head.head_roll(40), 0)
        self.assertEqual(head.head_roll(60), -4)
        self.assertEqual(head.head_roll(80), 0)
        self.assertTrue(all(abs(head.head_roll(i)) <= 4 for i in range(81)))
        for invalid in (-1, 81, True, 1.5):
            with self.assertRaises(ValueError):
                head.head_roll(invalid)

    def test_unapproved_source_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / head.SOURCE
            source.parent.mkdir(parents=True)
            source.write_text('not the canonical source')
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                head.capture_head(root, root / 'preview.mp4')
            self.assertFalse((root / 'preview.mp4').exists())

    @unittest.skipUnless(importlib.util.find_spec('playwright') and shutil.which('chromium') and shutil.which('ffmpeg') and shutil.which('ffprobe'), 'local browser and FFmpeg required')
    def test_actual_source_head_preview(self):
        root = Path(__file__).resolve().parents[2]
        source = root / head.SOURCE
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        self.assertEqual(before, head.SOURCE_SHA256)
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'head.mp4'
            result = head.capture_head(root, output, chromium=shutil.which('chromium'))
            self.assertEqual(result['artifact']['decoded_frames'], 81)
            self.assertEqual(result['artifact']['fps'], 24)
            self.assertEqual((result['artifact']['width'], result['artifact']['height']), (640, 448))
            self.assertGreater(result['frame_variation']['unique_frames'], 1)
            self.assertEqual(result['pivot_px'], [350, 218])
            for key in ('gpu_render', 'yaw_animated', 'gaze_animated', 'blink_animated'):
                self.assertFalse(result[key])
            self.assertTrue(result['visual_review_required'])
            original = output.read_bytes()
            with self.assertRaisesRegex(ValueError, 'new MP4'):
                head.capture_head(root, output, chromium=shutil.which('chromium'))
            self.assertEqual(output.read_bytes(), original)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
