"""CPU-only integration checks with real FFmpeg-generated MP4 bytes.

No generative model, GPU, network or character image is required. These tests
exercise the real decoder/metadata path rather than mocking ffprobe output.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from Zoeanimation.adapters.wan_animate_2.artifact_validation import (
    VideoArtifactError, validate_video_artifact,
)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and ffprobe are required for real decode tests")
class RealDecodeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "generated.mp4"
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "lavfi", "-i", "color=c=purple:s=64x64:r=24",
            "-frames:v", "8", "-an", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-y", str(self.path),
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=30, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.fail(f"FFmpeg fixture creation failed: {type(exc).__name__}")
        if result.returncode:
            self.fail(f"FFmpeg fixture creation failed: {result.stderr[:500]}")

    def test_real_mp4_decodes_eight_frames(self):
        metadata = validate_video_artifact(
            self.path, width=64, height=64, fps=24, min_frames=8,
            expected_frames=8,
        )
        self.assertEqual(metadata["decoded_frames"], 8)
        self.assertEqual(metadata["codec"], "h264")
        self.assertGreater(metadata["size_bytes"], 0)

    def test_real_mp4_missing_frames_fail(self):
        with self.assertRaisesRegex(VideoArtifactError, "frame count does not match"):
            validate_video_artifact(
                self.path, width=64, height=64, fps=24, expected_frames=81,
            )

    def test_81_frame_smoke_artifact_contract(self):
        target = Path(self.temp.name) / "zoe-81-frame-smoke.mp4"
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "lavfi", "-i", "color=c=purple:s=64x64:r=24",
            "-frames:v", "81", "-an", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-y", str(target),
        ]
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[:500])
        metadata = validate_video_artifact(
            target, width=64, height=64, fps=24, expected_frames=81,
        )
        self.assertEqual(metadata["decoded_frames"], 81)
        self.assertAlmostEqual(metadata["duration_seconds"], 81 / 24, places=2)

    def test_real_portrait_video_preserves_source_aspect_at_target_area(self):
        # Image 1080x1920 gives a 9:16 portrait output, rather than the
        # literal 160x240 target-area settings; validates the real decoder.
        target = Path(self.temp.name) / "portrait-81.mp4"
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc2=s=144x256:r=24",
            "-frames:v", "81", "-an", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-y", str(target),
        ]
        response = subprocess.run(
            command, capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(response.returncode, 0, response.stderr[:500])
        metadata = validate_video_artifact(
            target, width=160, height=240, fps=24,
            expected_frames=81, reference_size=(1080, 1920),
        )
        self.assertEqual((metadata["width"], metadata["height"]), (144, 256))
        self.assertEqual(metadata["decoded_frames"], 81)

    def test_real_mp4_wrong_dimensions_fail(self):
        with self.assertRaisesRegex(VideoArtifactError, "dimensions"):
            validate_video_artifact(self.path, width=128, height=64, fps=24)

    def test_corrupted_mp4_fails_decode(self):
        self.path.write_bytes(b"not a playable MP4")
        with self.assertRaises(VideoArtifactError):
            validate_video_artifact(self.path, width=64, height=64, fps=24)


if __name__ == "__main__":
    unittest.main()
