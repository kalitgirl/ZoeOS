import unittest
from Zoeanimation.quantization_probe import inspect_quantization


class QuantizationProbeTests(unittest.TestCase):
    def test_zero(self):
        for bits in (4, 8):
            self.assertEqual(inspect_quantization((0., 0.), bits)["rmse"], 0.)

    def test_endpoints(self):
        for bits in (4, 8):
            self.assertEqual(inspect_quantization((-1., 0., 1.), bits)["max_absolute_error"], 0.)

    def test_payload_rounding(self):
        self.assertEqual(inspect_quantization((1., 2., 3.), 4)["hypothetical_packed_payload_bytes"], 2)
        self.assertEqual(inspect_quantization((1., 2., 3.), 8)["hypothetical_packed_payload_bytes"], 3)

    def test_error_bound(self):
        values = tuple(i / 31 for i in range(-31, 32))
        for bits in (4, 8):
            report = inspect_quantization(values, bits)
            self.assertLessEqual(report["max_absolute_error"], report["scale"] / 2 + 1e-12)

    def test_invalid_inputs(self):
        for values, bits in (((), 4), ((True,), 8), ((float("nan"),), 4),
                             ((float("inf"),), 8), ((1.,), 3), ((1.,), True),
                             ((1e31,), 4), ((10**1000,), 4), ([1.], 8)):
            with self.subTest(values=values, bits=bits), self.assertRaises(ValueError):
                inspect_quantization(values, bits)

    def test_no_readiness_claim(self):
        report = inspect_quantization((0.1, 1.), 8)
        for key in ("model_compatibility_verified", "runtime_memory_verified",
                    "performance_verified", "generation_ready"):
            self.assertFalse(report[key])


if __name__ == "__main__":
    unittest.main()
