"""Provider detection is never evidence of GPU execution."""
import builtins
import importlib.util
import sys
import unittest
from unittest.mock import patch

from Zoeanimation.coreml_provider_probe import probe


class CoreMLProviderProbeTests(unittest.TestCase):
    def test_limits(self):
        for kwargs in ({"size": True}, {"size": 0}, {"size": 513},
                       {"compute_units": "ALL"}, {"compute_units": None}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                probe(**kwargs)

    def test_missing_runtime_is_not_acceleration(self):
        real_import = builtins.__import__
        def without_ort(name, *args, **kwargs):
            if name == "onnxruntime":
                raise ImportError("optional runtime absent")
            return real_import(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=without_ort):
            report = probe(size=16)
        self.assertEqual(report["status"], "needs_setup")
        self.assertFalse(report["gpu_execution_verified"])
        self.assertFalse(report["generation_ready"])

    @unittest.skipUnless(sys.platform == "darwin" and importlib.util.find_spec("onnxruntime")
                         and importlib.util.find_spec("numpy"), "Optional macOS runtime absent")
    def test_actual_assignment(self):
        import onnxruntime as ort
        if "CoreMLExecutionProvider" not in ort.get_available_providers():
            self.skipTest("CoreML provider absent")
        for units in ("CPUOnly", "CPUAndGPU"):
            with self.subTest(units=units):
                report = probe(size=32, compute_units=units)
                self.assertIn(report["status"], ("cpu_fallback_observed", "coreml_assignment_observed"), report)
                self.assertTrue(report["assigned_providers"])
                self.assertFalse(report["gpu_execution_verified"])
                self.assertFalse(report["generation_ready"])
