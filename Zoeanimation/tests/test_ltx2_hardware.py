import unittest
from Zoeanimation.adapters.ltx2.hardware import assess, resolution_alternatives
from Zoeanimation.adapters.ltx2.request import AnimationRequest
from Zoeanimation.adapters.ltx2.planning import plan


class HardwareTests(unittest.TestCase):
    def test_unknown_peak(self):
        self.assertEqual(assess("cuda", 24).memory_status, "measurement_required")

    def test_measured_peak(self):
        self.assertEqual(assess("cuda", 8, 12).memory_status, "insufficient_vram")
        result = assess("cuda", 24, 12)
        self.assertEqual(result.memory_status, "measured_peak_within_capacity")
        self.assertFalse(result.execution_ready)

    def test_unverified_backend(self):
        self.assertEqual(assess("mps", 16, 8).memory_status, "backend_unverified")

    def test_invalid_memory(self):
        for value in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                assess("cuda", value)

    def test_alternatives_preserve_ratio_and_budget(self):
        request = AnimationRequest("Zoe walks", width=1536, height=1024)
        options = resolution_alternatives(request, max_output_bytes=128 * 1024**2)
        self.assertTrue(options)
        for option in options:
            self.assertEqual(option.width * request.height, option.height * request.width)
            self.assertLess(option.width, request.width)
            self.assertEqual(option.prompt, request.prompt)
            self.assertLessEqual(plan(option).output_buffer_bytes, 128 * 1024**2)
