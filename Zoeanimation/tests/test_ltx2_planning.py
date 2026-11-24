import unittest
from Zoeanimation.adapters.ltx2.request import AnimationRequest
from Zoeanimation.adapters.ltx2.planning import plan


class PlanningTests(unittest.TestCase):
    def test_default_plan(self):
        result = plan(AnimationRequest("Zoe waves"))
        self.assertEqual(result.frames, 121)
        self.assertEqual(result.output_buffer_bytes, 768 * 512 * 121 * 3)
        self.assertFalse(result.execution_ready)
        self.assertFalse(result.alignment_verified)

    def test_reject_unaligned_dimensions(self):
        with self.assertRaises(ValueError):
            plan(AnimationRequest("Zoe waves", width=769))

    def test_budget(self):
        with self.assertRaises(ValueError):
            plan(AnimationRequest("Zoe waves"), max_output_bytes=1024)

    def test_aligned_frame_count_unchanged(self):
        result = plan(AnimationRequest("Zoe waves", fps=25, duration_seconds=1))
        self.assertEqual(result.frames, 25)
