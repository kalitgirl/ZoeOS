import sys
import unittest
from unittest.mock import patch

from Zoeanimation.performance_probe import benchmark


class PerformanceLimitTests(unittest.TestCase):
    def test_individual_limits(self):
        for args in ({"size": 1025}, {"warmup": 21}, {"iterations": 101}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                benchmark(**args)

    def test_combined_limit(self):
        with self.assertRaises(ValueError):
            benchmark(size=1024, warmup=20, iterations=20)

    def test_missing_runtime_never_claims_readiness(self):
        with patch.dict(sys.modules, torch=None):
            report = benchmark()
        self.assertFalse(report["generation_ready"])
        self.assertFalse(report["state_modified"])
        self.assertFalse(report["diagnostics"]["system_ram_peak_measured"])
        self.assertFalse(report["diagnostics"]["model_inference_measured"])


if __name__ == "__main__":
    unittest.main()
