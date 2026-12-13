import unittest
from unittest.mock import patch

from Zoeanimation.precision_probe import PRECISIONS, probe_precision


class PrecisionProbeTests(unittest.TestCase):
    def test_no_consent_no_import(self):
        with patch("builtins.__import__", side_effect=AssertionError("imported")):
            report = probe_precision("cuda")
        self.assertEqual(set(report["results"].values()), {"not_tested"})
        self.assertFalse(report["generation_ready"])

    def test_invalid_parameters(self):
        for args, kwargs in (("remote", {}), ("cpu", {"confirm": 1}),
                             ("cuda", {"device_index": -1}), ("cuda", {"device_index": True})):
            with self.subTest(args=args, kwargs=kwargs), self.assertRaises(ValueError):
                probe_precision(args, **kwargs)

    def test_missing_torch(self):
        with patch.dict("sys.modules", {"torch": None}):
            report = probe_precision("cpu", confirm=True)
        self.assertEqual(set(report["results"].values()), {"not_tested"})

    def test_actual_cpu_when_torch_installed(self):
        try:
            import torch
        except ImportError:
            self.skipTest("Torch is optional")
        report = probe_precision("cpu", confirm=True)
        self.assertEqual(report["results"]["fp32"], "passed")
        self.assertEqual(set(report["results"]), set(PRECISIONS))
        self.assertFalse(report["generation_ready"])


if __name__ == "__main__":
    unittest.main()
