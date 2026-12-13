import json
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from Zoeanimation import performance_probe as probe
from Zoeanimation.resource_budget import Budget, Configuration, Inventory, propose_configurations


class PerformanceTests(unittest.TestCase):
    def test_defaults_and_missing_runtime(self):
        with patch.dict(sys.modules, torch=None):
            report = probe.benchmark()
        self.assertEqual((report["warmup"], report["iterations"]), (5, 20))
        self.assertTrue(all(row["status"] == "not_tested" for row in report["results"].values()))
        self.assertIn("error", report["diagnostics"])

    def test_hardware_mismatch(self):
        torch = MagicMock()
        torch.__version__ = "test"
        torch.version.hip = "6"
        torch.backends.mps.is_available.return_value = False
        torch.cuda.device_count.return_value = 1
        with patch.dict(sys.modules, torch=torch):
            for backend, index in (("cuda", 0), ("rocm", 1), ("mps", 0)):
                with self.subTest(backend=backend):
                    self.assertIn("error", probe.benchmark(backend, device_index=index)["diagnostics"])
        torch.mm.assert_not_called()

    def test_invalid_arguments(self):
        for args in ({"backend": "auto"}, {"size": 0}, {"warmup": True},
                     {"device_index": -1}, {"iterations": 0}):
            with self.assertRaises(ValueError):
                probe.benchmark(**args)

    def test_timing_memory_and_synchronization(self):
        for backend in ("cuda", "mps"):
            with self.subTest(backend=backend):
                torch = MagicMock()
                torch.mps.current_allocated_memory.side_effect = [45, 75]
                torch.cuda.max_memory_allocated.return_value = 123
                with patch.object(probe, "perf_counter_ns", side_effect=[0, 1000000, 2000000, 5000000]):
                    row = probe._measure(torch, SimpleNamespace(type=backend), None,
                                         [MagicMock(), MagicMock()], MagicMock(), 5, 2)
                self.assertEqual(torch.mm.call_count, 7)
                self.assertEqual(getattr(torch, backend).synchronize.call_count, 3)
                self.assertEqual(row["median_ms"], 2)
                self.assertAlmostEqual(row["p95_ms"], 2.9)
                if backend == "cuda":
                    torch.cuda.reset_peak_memory_stats.assert_called_once()
                    self.assertEqual(row["peak_gpu_allocated_bytes"], 123)
                else:
                    self.assertIsNone(row["peak_gpu_allocated_bytes"])
                    self.assertEqual(row["max_sampled_gpu_allocated_bytes"], 75)

    def test_one_precision_error_does_not_cancel_later_measurements(self):
        torch = MagicMock()
        torch.__version__ = "test"
        with patch.dict(sys.modules, torch=torch), patch.object(
            probe, "_measure", side_effect=[{"status": "measured"}, RuntimeError("kernel unavailable"),
                                            {"status": "measured"}]
        ) as measure:
            report = probe.benchmark()
        self.assertEqual(measure.call_count, 3)
        self.assertEqual(report["results"]["fp16"], {"status": "error", "reason": "kernel unavailable"})
        self.assertEqual(report["results"]["bf16"]["status"], "measured")

    def test_local_cpu_measurement(self):
        try:
            import torch
        except ImportError:
            self.skipTest("PyTorch unavailable")
        state = torch.get_rng_state()
        report = probe.benchmark(size=16, iterations=1, warmup=0)
        json.dumps(report, allow_nan=False)
        self.assertTrue(torch.equal(state, torch.get_rng_state()))
        fp32 = report["results"]["fp32"]
        self.assertEqual(fp32["rmse"], 0)
        self.assertGreater(fp32["median_ms"], 0)
        self.assertEqual(fp32["median_ms"], fp32["p95_ms"])
        for row in report["results"].values():
            if row["status"] == "measured":
                self.assertIsNone(row["peak_gpu_allocated_bytes"])
                self.assertLess(row["rmse"], 0.1)
            else:
                self.assertTrue(row["reason"])

    def test_advice_preserves_existing_decision(self):
        request = Configuration("test", "rev", "cpu", "fp32", 32, 32, 1, "none")
        alternative = replace(request, precision="bf16")
        budgets = (Budget(alternative, "fixture", 0, 1, 0, 1),)
        inventory = Inventory("cpu", frozenset({"bf16"}), None, 10, 10)
        report = {"scope": "synthetic_square_matmul", "backend": "cpu",
                  "results": {"fp32": {"status": "measured"}, "bf16": {"status": "error"}}}
        original = propose_configurations(request, budgets, inventory)
        result = propose_configurations(request, budgets, inventory, performance_report=report)
        self.assertEqual(result["requested_report"].pop("precision_benchmark"), report["results"]["fp32"])
        self.assertEqual(result["alternatives"][0].pop("precision_benchmark"), report["results"]["bf16"])
        self.assertEqual(result.pop("performance_report"), report)
        self.assertEqual(result, original)
        with self.assertRaises(ValueError):
            propose_configurations(request, budgets, inventory, performance_report=dict(report, backend="mps"))
