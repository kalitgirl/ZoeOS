"""Real CPU FFmpeg tests; synthetic footage, never a Zoe likeness claim."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from Zoeanimation.adapters.wan_animate_2.visual_review import build_review


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class VisualReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.reference = self.root / "reference.png"
        self.video = self.root / "motion.mp4"
        self.destination = self.root / "review"
        self._ffmpeg("-f", "lavfi", "-i", "color=purple:s=64x80", "-frames:v", "1", "-threads", "1", str(self.reference))
        self._video(81, 24)

    def _ffmpeg(self, *args):
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], check=True, capture_output=True, timeout=30)

    def _video(self, count, fps):
        self._ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=64x80:r={fps}", "-frames:v", str(count), "-c:v", "libx264", "-threads", "1", str(self.video))

    def test_review_bundle(self):
        output = build_review(self.reference, self.video, self.destination)
        report = json.loads((output / "review.json").read_text())
        self.assertEqual(report["status"], "pending_human_review")
        self.assertEqual([s["frame_index"] for s in report["samples"]], list(range(0, 81, 10)))
        self.assertEqual(len(report["checks"]), 5)
        self.assertTrue(all(c["status"] == "not_reviewed" for c in report["checks"]))
        self.assertEqual(len(report["source_fingerprints"]["video"]["sha256"]), 64)
        for name, dimensions in (("reference.png", "160,200"), ("contact_sheet.png", "480,600")):
            size = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(output / name)], text=True).strip()
            self.assertEqual(size, dimensions)

    def test_wrong_frame_count_rejected(self):
        self._video(80, 24)
        with self.assertRaisesRegex(ValueError, "81 decoded frames"):
            build_review(self.reference, self.video, self.destination)
        self.assertFalse(self.destination.exists())

    def test_wrong_fps_rejected(self):
        self._video(81, 25)
        with self.assertRaisesRegex(ValueError, "24 FPS"):
            build_review(self.reference, self.video, self.destination)
        self.assertFalse(self.destination.exists())

    def test_existing_review_preserved(self):
        self.destination.mkdir()
        old = self.destination / "review.json"
        old.write_text("existing review")
        with self.assertRaisesRegex(ValueError, "already exists"):
            build_review(self.reference, self.video, self.destination)
        self.assertEqual(old.read_text(), "existing review")

    def test_bad_reference_does_not_publish(self):
        self.reference.write_bytes(b"invalid image")
        with self.assertRaises(subprocess.CalledProcessError):
            build_review(self.reference, self.video, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.root.glob(".zoe-review-*")), [])


if __name__ == "__main__":
    unittest.main()
