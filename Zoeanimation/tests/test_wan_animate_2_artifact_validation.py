"""Offline ffprobe contract tests; no GPU, model, or real video required."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2.artifact_validation import (
    VideoArtifactError, validate_video_artifact,
)


class VideoArtifactValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.video = Path(self.temp.name) / "zoe.mp4"
        self.video.write_bytes(b"fake fixture; ffprobe is mocked")
        self.metadata = {
            "streams": [{
                "codec_type": "video", "codec_name": "h264",
                "width": 640, "height": 800,
                "avg_frame_rate": "24/1", "nb_read_frames": "81",
            }],
            "format": {"duration": "3.375", "format_name": "mov,mp4,m4a,3gp,3g2,mj2"},
        }

    def check(self, metadata=None, *, returncode=0, stdout=None, **validator_kwargs):
        response = subprocess.CompletedProcess(
            args=["ffprobe"], returncode=returncode,
            stdout=json.dumps(self.metadata if metadata is None else metadata)
            if stdout is None else stdout,
            stderr="invalid video" if returncode else "",
        )
        with patch(
            "Zoeanimation.adapters.wan_animate_2.artifact_validation.shutil.which",
            return_value="/usr/bin/ffprobe",
        ), patch(
            "Zoeanimation.adapters.wan_animate_2.artifact_validation.subprocess.run",
            return_value=response,
        ) as runner:
            result = validate_video_artifact(
                self.video, width=640, height=800, fps=24, **validator_kwargs,
            )
        self.assertIn("-count_frames", runner.call_args.args[0])
        return result

    def test_valid_video_has_verified_metadata(self):
        result = self.check()
        self.assertEqual(result["decoded_frames"], 81)
        self.assertEqual(result["codec"], "h264")
        self.assertEqual(result["duration_seconds"], 3.375)

    def test_valid_webm(self):
        self.video = self.video.with_suffix(".webm")
        self.video.write_bytes(b"fixture")
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["codec_name"] = "vp9"
        self.assertEqual(self.check(data)["codec"], "vp9")

    def test_missing_or_empty_artifact_rejected(self):
        self.video.unlink()
        with self.assertRaisesRegex(VideoArtifactError, "missing or empty"):
            validate_video_artifact(self.video, width=640, height=800, fps=24)
        self.video.write_bytes(b"")
        with self.assertRaisesRegex(VideoArtifactError, "missing or empty"):
            validate_video_artifact(self.video, width=640, height=800, fps=24)

    def test_missing_ffprobe_rejected(self):
        with patch(
            "Zoeanimation.adapters.wan_animate_2.artifact_validation.shutil.which",
            return_value=None,
        ):
            with self.assertRaisesRegex(VideoArtifactError, "ffprobe is required"):
                validate_video_artifact(self.video, width=640, height=800, fps=24)

    def test_probe_failure_rejected(self):
        with self.assertRaisesRegex(VideoArtifactError, "could not decode"):
            self.check(returncode=1)

    def test_invalid_json_rejected(self):
        with self.assertRaisesRegex(VideoArtifactError, "invalid JSON"):
            self.check(stdout="{not-json")

    def test_wrong_dimensions_rejected(self):
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["height"] = 720
        with self.assertRaisesRegex(VideoArtifactError, "dimensions"):
            self.check(data)

    def test_portrait_reference_accepts_native_aspect_frame_size(self):
        # Official Wan Animate 2 uses 640*800 as target AREA, not fixed W/H.
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["width"] = 576
        data["streams"][0]["height"] = 864
        result = self.check(data, reference_size=(1024, 1536))
        self.assertEqual((result["width"], result["height"]), (576, 864))

    def test_reference_aspect_mismatch_rejected(self):
        with self.assertRaisesRegex(VideoArtifactError, "aspect ratio"):
            self.check(reference_size=(1024, 1536))

    def test_reference_area_too_small_rejected(self):
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["width"] = 320
        data["streams"][0]["height"] = 480
        with self.assertRaisesRegex(VideoArtifactError, "target area"):
            self.check(data, reference_size=(1024, 1536))

    def test_invalid_reference_size_rejected(self):
        with self.assertRaisesRegex(ValueError, "reference_size"):
            self.check(reference_size=(0, 1536))

    def test_wrong_frame_rate_rejected(self):
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["avg_frame_rate"] = "30/1"
        with self.assertRaisesRegex(VideoArtifactError, "frame rate"):
            self.check(data)

    def test_no_decoded_frames_rejected(self):
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["nb_read_frames"] = "N/A"
        with self.assertRaisesRegex(VideoArtifactError, "decoded frame count"):
            self.check(data)

    def test_codec_container_mismatch_rejected(self):
        data = json.loads(json.dumps(self.metadata))
        data["streams"][0]["codec_name"] = "vp9"
        with self.assertRaisesRegex(VideoArtifactError, "container/codec"):
            self.check(data)

    def test_inconsistent_duration_rejected(self):
        data = json.loads(json.dumps(self.metadata))
        data["format"]["duration"] = "0.1"
        with self.assertRaisesRegex(VideoArtifactError, "duration is inconsistent"):
            self.check(data)


if __name__ == "__main__":
    unittest.main()
