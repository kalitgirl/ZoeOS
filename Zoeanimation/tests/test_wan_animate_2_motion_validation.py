"""CPU-only end-to-end FFmpeg regression checks for the frozen-video guard."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2.motion_validation import (
    FrozenVideoError, inspect_frame_variation,
)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required for real decode tests")
class MotionVideoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def _make(self, *, moving: bool, frames: int = 81) -> Path:
        out = self.root / ("moving" if moving else "frozen")
        out = out.with_suffix(".mp4")
        source = ("testsrc2=s=64x64:r=24" if moving
                  else "color=c=purple:s=64x64:r=24")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
               "-f", "lavfi", "-i", source, "-frames:v", str(frames),
               "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        return out

    def test_rejects_81_frame_static_image_video(self):
        target = self._make(moving=False)
        with self.assertRaisesRegex(FrozenVideoError, "frozen"):
            inspect_frame_variation(target, expected_frames=81)

    def test_accepts_81_frame_changing_pattern(self):
        target = self._make(moving=True)
        report = inspect_frame_variation(target, expected_frames=81)
        self.assertEqual(report["decoded_frames"], 81)
        self.assertGreaterEqual(report["unique_frames"], 2)

    def test_rejects_wrong_frame_count(self):
        target = self._make(moving=True, frames=80)
        with self.assertRaisesRegex(FrozenVideoError, "frame count"):
            inspect_frame_variation(target, expected_frames=81)

    def test_missing_ffmpeg_blocks(self):
        target = self._make(moving=True)
        with patch("Zoeanimation.adapters.wan_animate_2.motion_validation.shutil.which", return_value=None):
            with self.assertRaisesRegex(FrozenVideoError, "ffmpeg is required"):
                inspect_frame_variation(target, expected_frames=81)

    def test_missing_video_blocks(self):
        with self.assertRaisesRegex(FrozenVideoError, "missing or empty"):
            inspect_frame_variation(self.root / "missing.mp4", expected_frames=81)


if __name__ == "__main__":
    unittest.main()
