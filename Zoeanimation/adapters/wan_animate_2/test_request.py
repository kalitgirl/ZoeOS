"""Offline request-plan contract tests. Dummy media files; no decode or model imports."""
import tempfile
import unittest
from pathlib import Path

from request import MODEL_IDS, WanAnimate2Request, prepare_request


class RequestPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.image = self.root / "reference.png"
        self.video = self.root / "drive.mp4"
        self.output = self.root / "output.mp4"
        self.image.write_bytes(b"fixture")
        self.video.write_bytes(b"fixture")

    def tearDown(self):
        self.temp.cleanup()

    def request(self, **kwargs):
        values = dict(reference_image=self.image, driving_video=self.video,
                      prompt="Zoe follows the driving motion", output_path=self.output)
        values.update(kwargs)
        # output_path is intentionally part of the user's request contract,
        # but prepare_request's currently supported schema remains plan-only.
        values.pop("output_path", None)
        return WanAnimate2Request(**values)

    def test_distilled_plan_is_review_only(self):
        plan = prepare_request(self.request())
        self.assertEqual(plan.adapter_id, "wan_animate_2")
        self.assertEqual(plan.model_id, MODEL_IDS["distilled"])
        self.assertEqual(plan.num_inference_steps, 10)
        self.assertEqual(plan.guidance_scale, 1.0)
        self.assertFalse(plan.generation_ready)
        self.assertFalse(plan.state_modified)
        self.assertEqual(plan.status, "needs_validation")

    def test_base_preset(self):
        plan = prepare_request(self.request(preset="base"))
        self.assertEqual(plan.model_id, MODEL_IDS["base"])
        self.assertEqual(plan.num_inference_steps, 40)
        self.assertEqual(plan.guidance_scale, 3.0)

    def test_relative_paths_rejected(self):
        with self.assertRaisesRegex(ValueError, "absolute local path"):
            prepare_request(self.request(reference_image=Path("relative.png")))

    def test_invalid_media_extension_rejected(self):
        other = self.root / "reference.gif"
        other.write_bytes(b"fixture")
        with self.assertRaisesRegex(ValueError, "unsupported file extension"):
            prepare_request(self.request(reference_image=other))

    def test_frame_convention_rejected(self):
        with self.assertRaisesRegex(ValueError, r"4k\+1"):
            prepare_request(self.request(segment_frame_length=80))

    def test_unknown_preset_rejected(self):
        with self.assertRaisesRegex(ValueError, "preset"):
            prepare_request(self.request(preset="lite"))

    def test_blank_prompt_rejected(self):
        with self.assertRaisesRegex(ValueError, "nonempty"):
            prepare_request(self.request(prompt="  "))


if __name__ == "__main__":
    unittest.main()
