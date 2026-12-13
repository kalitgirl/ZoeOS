"""Optional ONNX CPU diagnostics must never promote animation generation."""
import builtins
import importlib.util
import unittest
from unittest.mock import patch
from Zoeanimation.onnx_cpu_probe import benchmark, _graph


class OnnxCPUProbeTests(unittest.TestCase):
    def test_limits(self):
        for kwargs in ({"size": True}, {"size": 0}, {"size": 1025}, {"threads": 9},
                       {"iterations": 0}, {"warmup": 11},
                       {"size": 1024, "iterations": 50}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                benchmark(**kwargs)

    def test_graph_is_deterministic(self):
        self.assertEqual(_graph(32), _graph(32))
        self.assertNotEqual(_graph(32), _graph(64))

    def test_absent_dependency_does_not_promote(self):
        real_import = builtins.__import__
        def without_ort(name, *args, **kwargs):
            if name == "onnxruntime":
                raise ImportError("simulated missing ONNX Runtime")
            return real_import(name, *args, **kwargs)
        # Do not restore the entire sys.modules dictionary: unloading a newly
        # imported NumPy extension can make a later native import fail.
        with patch("builtins.__import__", side_effect=without_ort):
            result = benchmark(size=8, iterations=1, warmup=0)
        self.assertEqual(result["status"], "needs_setup")
        self.assertFalse(result["generation_ready"])

    @unittest.skipUnless(importlib.util.find_spec("onnxruntime") and
                         importlib.util.find_spec("numpy"), "Optional ONNX Runtime absent")
    def test_actual_cpu(self):
        result = benchmark(size=32, iterations=3, warmup=1, threads=1)
        self.assertEqual(result["status"], "measured", result)
        self.assertEqual(result["provider"], "CPUExecutionProvider")
        self.assertGreater(result["median_ms"], 0)
        self.assertLess(result["rmse"], 0.0001)
        self.assertFalse(result["generation_ready"])
        self.assertFalse(result["animation_model_inference_measured"])


if __name__ == "__main__":
    unittest.main()
