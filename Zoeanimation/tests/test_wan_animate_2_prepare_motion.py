"""Real FFmpeg tests using synthetic footage, not actual human motion."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from Zoeanimation.adapters.wan_animate_2.prepare_motion import MotionPreparationError, prepare_motion
from Zoeanimation.adapters.wan_animate_2.motion_validation import FrozenVideoError
from Zoeanimation.adapters.wan_animate_2.provenance import fingerprint_file


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PrepareMotionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source.mp4"
        self.output = self.root / "prepared.mp4"

    def make_video(self, pattern="testsrc2", duration=5):
        source = "testsrc2=s=80x120:r=30" if pattern == "testsrc2" else "color=purple:s=80x120:r=30"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", source,
                        "-t", str(duration), "-c:v", "libx264", "-threads", "1", str(self.source)],
                       check=True, capture_output=True, timeout=30)

    def test_trim_resample_and_preserve_source(self):
        self.make_video()
        original = fingerprint_file(self.source)
        report = prepare_motion(self.source, self.output, start_seconds=0.5)
        self.assertEqual((report["decoded_frames"], report["fps"]), (81, 24))
        self.assertEqual(report["dimensions"], [80, 120])
        self.assertFalse(report["motion_reference_reviewed"])
        self.assertEqual(report["source_fingerprint"], original)
        self.assertEqual(fingerprint_file(self.source), original)
        self.assertEqual(report["output_fingerprint"], fingerprint_file(self.output))

    def test_short_segment_not_extended(self):
        self.make_video(duration=2)
        with self.assertRaisesRegex(MotionPreparationError, "81 decoded frames"):
            prepare_motion(self.source, self.output)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".zoe-motion-*")), [])

    def test_frozen_clip_rejected(self):
        self.make_video(pattern="static")
        with self.assertRaises(FrozenVideoError):
            prepare_motion(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_existing_output_preserved(self):
        self.make_video()
        self.output.write_bytes(b"existing clip")
        with self.assertRaisesRegex(ValueError, "already exists"):
            prepare_motion(self.source, self.output)
        self.assertEqual(self.output.read_bytes(), b"existing clip")

    def test_invalid_start_rejected(self):
        self.make_video()
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            prepare_motion(self.source, self.output, start_seconds=-1)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
