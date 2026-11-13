"""Exercise the capture contract; the browser fixture is not Zoe artwork."""
import hashlib
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2 import rig_capture as rig


class RigCaptureTests(unittest.TestCase):
    def test_pose_has_neutral_endpoints_and_gentle_peak(self):
        self.assertEqual(rig.pose_at(0), rig.pose_at(80))
        self.assertTrue(all(v == 0 for v in rig.pose_at(0).values()))
        self.assertEqual(rig.pose_at(40)["el"], 14)
        self.assertLess(abs(rig.pose_at(41)["el"] - rig.pose_at(40)["el"]), 0.1)
        with self.assertRaises(ValueError):
            rig.pose_at(81)

    def test_source_mismatch_rejected_before_browser(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / rig.SOURCE
            source.parent.mkdir(parents=True)
            source.write_text("not the approved rig")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                rig.capture(root, root / "preview.mp4")
            self.assertFalse((root / "preview.mp4").exists())

    @unittest.skipUnless(importlib.util.find_spec("playwright") and shutil.which("chromium") and shutil.which("ffmpeg") and shutil.which("ffprobe"), "local browser and FFmpeg required")
    def test_real_browser_capture_fixture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / rig.SOURCE
            source.parent.mkdir(parents=True)
            # Test-only canvas with the same draw/vals/imgs surface as the source rig.
            source.write_text('''<canvas id="c" width="700" height="1000"></canvas><script>
            const imgs=Array.from({length:17},()=>({complete:true,naturalWidth:1}));
            const vals={}; const c=document.getElementById('c'),ctx=c.getContext('2d');
            function draw(){ctx.clearRect(0,0,700,1000);ctx.fillStyle='purple';
            ctx.fillRect(300+(vals.el||0)*5,100,100,600);}draw();</script>''')
            with patch.object(rig, "SOURCE_SHA256", hashlib.sha256(source.read_bytes()).hexdigest()):
                output = root / "preview.mp4"
                report = rig.capture(root, output, chromium=shutil.which("chromium"))
                self.assertEqual(report["artifact"]["decoded_frames"], 81)
                self.assertGreater(report["frame_variation"]["unique_frames"], 1)
                self.assertFalse(report["gpu_render"])
                self.assertFalse(report["head_and_gaze_animated"])
                with self.assertRaisesRegex(ValueError, "new MP4"):
                    rig.capture(root, output, chromium=shutil.which("chromium"))


    @unittest.skipUnless(importlib.util.find_spec("playwright") and shutil.which("chromium") and shutil.which("ffmpeg") and shutil.which("ffprobe"), "local browser and FFmpeg required")
    def test_actual_pinned_v510_rig_capture(self):
        # Run against the real committed artwork and production validators,
        # never a patched digest, fixture canvas, or simulated video.
        checkout = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "zoe-v510-preview.mp4"
            report = rig.capture(checkout, output, chromium=shutil.which("chromium"))
            self.assertEqual(report["source_sha256"], rig.SOURCE_SHA256)
            self.assertEqual(report["artifact"]["decoded_frames"], 81)
            self.assertEqual(report["artifact"]["fps"], 24.0)
            self.assertEqual((report["artifact"]["width"], report["artifact"]["height"]), (700, 1000))
            self.assertGreater(report["frame_variation"]["unique_frames"], 1)
            self.assertFalse(report["gpu_render"])
            self.assertFalse(report["head_and_gaze_animated"])
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
