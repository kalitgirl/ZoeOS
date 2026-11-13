"""CPU workflow regression; the fixture artwork and video are not Zoe renders."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2 import canonical_reference as canonical
from Zoeanimation.adapters.wan_animate_2.prepare_motion import prepare_motion
from Zoeanimation.adapters.wan_animate_2.provenance import fingerprint_file
from Zoeanimation.adapters.wan_animate_2.visual_review import build_review
from Zoeanimation.wan_animate_2_smoke import run


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class CanonicalWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.reference = self.root / canonical.ARTWORK
        self.reference.parent.mkdir(parents=True)
        self.source = self.root / "synthetic-source.mp4"
        self.driving = self.root / "prepared.mp4"
        self.output = self.root / "not-rendered.mp4"
        self.review = self.root / "review"
        self.ffmpeg("-f", "lavfi", "-i", "color=purple:s=80x120", "-frames:v", "1",
                    "-threads", "1", str(self.reference))
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=80x120:r=30", "-t", "5",
                    "-c:v", "libx264", "-threads", "1", str(self.source))
        (self.root / canonical.PRIMARY_MANIFEST).write_text(json.dumps({
            "schema": "zoeos.primary-avatar.v1", "identity": "Zoe", "version": "5.10.00",
            "source_art_dir": canonical.ARTWORK.parent.as_posix(),
            "source_asset": "zoeos_ui/assets/zoe-v510-primary.html",
        }), encoding="utf-8")
        fingerprint = fingerprint_file(self.reference)
        for name, value in (("ARTWORK_SHA256", fingerprint["sha256"]),
                            ("ARTWORK_BYTES", fingerprint["size_bytes"])):
            pin = patch.object(canonical, name, value)
            pin.start()
            self.addCleanup(pin.stop)
        self.args = ["--canonical-root", str(self.root), "--driving-video", str(self.driving),
                     "--output", str(self.output)]

    def ffmpeg(self, *args):
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *args],
                       check=True, capture_output=True, timeout=30)

    def test_prepare_dry_run_and_review_share_fingerprints(self):
        prepared = prepare_motion(self.source, self.driving, start_seconds=0.5)
        plan = run(self.args)
        self.assertEqual(plan["mode"], "dry_run")
        self.assertFalse(plan["generation_verified"])
        self.assertFalse(self.output.exists())
        self.assertEqual(plan["source_fingerprints"]["driving_video"], prepared["output_fingerprint"])
        # Use prepared synthetic footage as a stand-in for a rendered clip;
        # this checks only the review plumbing, not generation or likeness.
        build_review(None, self.driving, self.review, canonical_root=self.root)
        manifest = json.loads((self.review / "review.json").read_text())
        self.assertEqual(manifest["canonical_reference"], plan["canonical_reference"])
        self.assertEqual(manifest["source_fingerprints"]["video"], prepared["output_fingerprint"])
        self.assertEqual(manifest["status"], "pending_human_review")
        self.assertTrue((self.review / "contact_sheet.png").is_file())

    def test_substitution_blocks_both_commands(self):
        prepare_motion(self.source, self.driving)
        self.reference.write_bytes(b"substituted artwork")
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            run(self.args)
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            build_review(None, self.driving, self.review, canonical_root=self.root)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.review.exists())


if __name__ == "__main__":
    unittest.main()
