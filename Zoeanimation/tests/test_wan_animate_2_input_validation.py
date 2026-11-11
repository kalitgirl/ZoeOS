"""Real FFmpeg CPU-only checks for source media before Wan checkpoint loading."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2.input_validation import (
    AnimationInputError, validate_inputs,
)


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "FFmpeg and ffprobe required for real decode tests",
)
class InputValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.image = self.root / "reference.png"
        self.video = self.root / "motion.mp4"
        self.makeimage()
        self.makevideo(81)

    def ff(self, args):
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *args],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-400:])

    def makeimage(self):
        self.ff([
            "-f", "lavfi", "-i", "color=c=purple:s=64x64",
            "-frames:v", "1", "-y", str(self.image),
        ])

    def makevideo(self, frames):
        self.ff([
            "-f", "lavfi", "-i", "testsrc2=s=64x64:r=24",
            "-frames:v", str(frames), "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-y", str(self.video),
        ])

    def test_valid_media(self):
        result = validate_inputs(self.image, self.video)
        self.assertEqual(result["driving_decoded_frames"], 81)
        self.assertEqual(result["driving_fps"], 24.0)
        self.assertEqual(result["image_dimensions"], [64, 64])

    def test_short_video_rejected(self):
        self.makevideo(80)
        with self.assertRaisesRegex(AnimationInputError, "too short"):
            validate_inputs(self.image, self.video)

    def test_corrupted_image_rejected(self):
        self.image.write_bytes(b"invalid image")
        with self.assertRaises(AnimationInputError):
            validate_inputs(self.image, self.video)

    def test_corrupted_driving_rejected(self):
        self.video.write_bytes(b"corrupt")
        with self.assertRaises(AnimationInputError):
            validate_inputs(self.image, self.video)

    def test_missing_ffmpeg_rejected(self):
        with patch(
            "Zoeanimation.adapters.wan_animate_2.input_validation.shutil.which",
            return_value=None,
        ):
            with self.assertRaisesRegex(AnimationInputError, "ffmpeg and ffprobe"):
                validate_inputs(self.image, self.video)

    def test_missing_reference_rejected(self):
        self.image.unlink()
        with self.assertRaisesRegex(AnimationInputError, "reference_image is missing"):
            validate_inputs(self.image, self.video)


if __name__ == "__main__":
    unittest.main()
