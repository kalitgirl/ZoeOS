"""Regression checks for the uploaded, pinned Zoe Studio actor."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from Zoeanimation.adapters.wan_animate_2.studio_capture import capture_studio, STUDIO_SHA256


class StudioCaptureTests(unittest.TestCase):
    def test_unapproved_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'wrong.html'
            source.write_text('not the approved studio')
            target = Path(folder)/'preview.mp4'
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                capture_studio(source,target)
            self.assertFalse(target.exists())

    @unittest.skipUnless(os.environ.get('ZOE_STUDIO_SOURCE') and shutil.which('chromium') and shutil.which('ffmpeg') and shutil.which('ffprobe'), 'approved studio and browser/media tools required')
    def test_actual_actor_capture(self):
        source=Path(os.environ['ZOE_STUDIO_SOURCE'])
        before=hashlib.sha256(source.read_bytes()).hexdigest()
        self.assertEqual(before,STUDIO_SHA256)
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'preview.mp4'
            report=capture_studio(source,target,chromium=shutil.which('chromium'))
            self.assertEqual(report['artifact']['decoded_frames'],81)
            self.assertEqual(report['artifact']['fps'],24)
            self.assertGreater(report['frame_variation']['unique_frames'],1)
            self.assertFalse(report['production_v510_equivalence_verified'])
            self.assertFalse(report['gpu_render'])
            original=target.read_bytes()
            with self.assertRaisesRegex(ValueError,'new MP4'):
                capture_studio(source,target,chromium=shutil.which('chromium'))
            self.assertEqual(target.read_bytes(),original)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),before)
