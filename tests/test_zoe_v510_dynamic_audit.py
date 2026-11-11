"""Unit checks for source-pinned v5.10 layout and repeatable pose-sweep metrics."""
from __future__ import annotations
import importlib.util
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=ROOT/"scripts"
sys.path.insert(0,str(SCRIPTS))

class DynamicReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location("dynamic_review", SCRIPTS/"audit_zoe_v510_dynamic.py")
        cls.review=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.review)
        cls.importer=__import__("import_zoe_rig_v510")

    def test_frame_samples_are_deterministic_and_bounded(self):
        r=self.review
        a,s=r.sample(0)
        self.assertEqual(s,"L")
        self.assertEqual(set(a),{"hl","hr","kl","kr","sl","sr","el","er"})
        self.assertTrue(all(math.isfinite(v) and abs(v)<=65 for v in a.values()))
        self.assertEqual(r.sample(12)[1],"R")
        self.assertEqual(r.sample(0),r.sample(0))
        with self.assertRaises(ValueError):r.sample(24)
        with self.assertRaises(ValueError):r.sample(0,17)

    def test_summary_reports_measured_ankle_proxy_and_alpha_deficits(self):
        frame=[]
        for i in range(24):
            side="L" if i<12 else "R"
            left_i=i if i<12 else 0
            right_i=0 if i<12 else i-12
            joints={name:{"center_alpha_coverage":.95} for name in self.review.JOINTS}
            if i==6:joints["ankleL"]["center_alpha_coverage"]=.1
            frame.append({"support":side,
                          "feet":{"L":{"x":100+left_i,"y":200},
                                  "R":{"x":300+right_i,"y":200}},
                          "joints":joints})
        report=self.review.summary(frame)
        self.assertEqual(report["max_unanchored_fk_ankle_shift_px_by_illustrative_support"],
                         {"L":11.0,"R":11.0})
        self.assertEqual(report["joint_centers_below_75pct_coverage"],["ankleL"])
        self.assertFalse(report["production_avatar_approved"])
        with self.assertRaises(ValueError):self.review.summary(frame[:3])

    def test_v510_css_is_pinned_and_keeps_actual_canvas_geometry(self):
        module=self.importer
        self.assertEqual(len(module.ORIGINAL_HTML_HASH),64)
        self.assertEqual(len(module.FIXED_HTML_HASH),64)
        self.assertEqual(module.STAGED_HTML_HASH,
                         "afcdff39202af2f6fa21c078c9cbe8bdf95998f960add25f69db0f9797f26d63")
        self.assertNotEqual(module.STAGED_HTML_HASH,module.FIXED_HTML_HASH)
        self.assertIn(b"align-items:flex-start",module.LAYOUT_TO)
        self.assertNotIn(b"align-items:flex-start",module.LAYOUT_FROM)
        review=(ROOT/"zoeos_ui/web/zoe-rig-v510-diagnostics.html").read_text()
        self.assertIn(module.STAGED_HTML_HASH,review)

    def test_v500_layout_is_also_checksum_guarded(self):
        v500=__import__("import_zoe_rig_v5")
        self.assertEqual(v500.REVIEW_FIXED_LAYOUT_SHA256,
                         "8d662968eb79fffb967999ddb43db7eebfe9391e3d86003baa6e90be31b489a4")
        self.assertIn(b"align-items:flex-start",v500.FLEX_TO)
        with self.assertRaisesRegex(ValueError,"layout change refused"):
            v500.prevent_review_canvas_stretch(b"not the exact preview")

if __name__=="__main__":
    unittest.main()
