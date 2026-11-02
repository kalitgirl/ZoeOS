"""Offline tests for the Wan-Animate-2 request contract; no model/GPU imports."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from Zoeanimation.adapters.wan_animate_2.request import (
    MODEL_IDS,
    WanAnimate2Request,
    prepare_request,
)


class WanAnimate2RequestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        self.image = root / "zoe-reference.png"
        self.video = root / "driving.mp4"
        self.image.write_bytes(b"fixture")
        self.video.write_bytes(b"fixture")

    def request(self, **changes):
        values = {
            "reference_image": self.image,
            "driving_video": self.video,
            "prompt": "  Zoe follows the actor's motion  ",
        }
        values.update(changes)
        return WanAnimate2Request(**values)

    def test_distilled_plan_is_review_only_and_uses_official_model_id(self):
        plan = prepare_request(self.request())
        self.assertEqual(plan.model_id, MODEL_IDS["distilled"])
        self.assertEqual(plan.num_inference_steps, 10)
        self.assertEqual(plan.guidance_scale, 1.0)
        self.assertEqual(plan.prompt, "Zoe follows the actor's motion")
        self.assertEqual(plan.adapter_id, "wan_animate_2")
        self.assertFalse(plan.generation_ready)
        self.assertFalse(plan.state_modified)
        self.assertEqual(plan.status, "needs_validation")

    def test_base_plan_defaults_to_40_steps_and_cfg(self):
        plan = prepare_request(self.request(preset="base"))
        self.assertEqual(plan.model_id, MODEL_IDS["base"])
        self.assertEqual(plan.num_inference_steps, 40)
        self.assertEqual(plan.guidance_scale, 5.0)

    def test_user_step_override_is_validated(self):
        self.assertEqual(prepare_request(self.request(num_inference_steps=7)).num_inference_steps, 7)
        for steps in [0, 101, True, 1.5]:
            with self.subTest(steps=steps):
                with self.assertRaises(ValueError):
                    prepare_request(self.request(num_inference_steps=steps))

    def test_invalid_prompt_preset_and_file_inputs_fail_closed(self):
        for changes in [
            {"prompt": "  "},
            {"preset": "lite"},
            {"reference_image": Path("relative.png")},
            {"driving_video": self.image},
            {"reference_image": self.image.parent / "missing.png"},
        ]:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    prepare_request(self.request(**changes))

    def test_frame_segment_convention_and_bounds(self):
        self.assertEqual(prepare_request(self.request(segment_frame_length=81)).segment_frame_length, 81)
        for length in [4, 80, 245, True]:
            with self.subTest(length=length):
                with self.assertRaises(ValueError):
                    prepare_request(self.request(segment_frame_length=length))

    def test_dimensions_and_fps_require_positive_bounded_integers(self):
        for field, value in [("width", 0), ("height", 2049), ("fps", 61), ("width", True)]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    prepare_request(self.request(**{field: value}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
