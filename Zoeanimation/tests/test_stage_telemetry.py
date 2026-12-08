import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Zoeanimation.execution_telemetry import StageTelemetry


class StageTelemetryTests(unittest.TestCase):
    def test_boundary_samples_are_not_peaks(self):
        cuda = Mock()
        cuda.current_device.return_value = 1
        cuda.memory_allocated.side_effect = [10, 80, 20]
        with patch("Zoeanimation.execution_telemetry.perf_counter_ns",
                   side_effect=[0, 1_000_000_000, 1_100_000_000, 3_100_000_000, 3_200_000_000]), patch(
                   "Zoeanimation.execution_telemetry._current_rss_bytes", side_effect=[100, 150, 120]):
            stages = StageTelemetry(SimpleNamespace(cuda=cuda), "cuda")
            stages.mark("model_loading")
            stages.mark("inference")
        result = stages.report()
        self.assertEqual(result["stage_host_wall_seconds"], {"model_loading": 1., "inference": 2.})
        self.assertEqual(result["max_sampled_rss_bytes"], 150)
        self.assertEqual(result["max_sampled_torch_allocated_bytes"], 80)
        self.assertEqual(result["cuda_device_index"], 1)
        self.assertEqual(result["memory_scope"], "boundary_samples_not_generation_peaks")
        self.assertFalse(result["accelerator_synchronized"])
        cuda.reset_peak_memory_stats.assert_not_called()
        cuda.synchronize.assert_not_called()

    def test_unknown_memory_remains_unknown(self):
        with patch("Zoeanimation.execution_telemetry._current_rss_bytes", return_value=None):
            stages = StageTelemetry(SimpleNamespace(), "mps")
            stages.mark("inference")
        result = stages.report()
        self.assertIsNone(result["max_sampled_rss_bytes"])
        self.assertIsNone(result["max_sampled_torch_allocated_bytes"])

    def test_duplicate_stage_rejected(self):
        stages = StageTelemetry(SimpleNamespace(), "cpu")
        stages.mark("inference")
        with self.assertRaises(ValueError):
            stages.mark("inference")

    def test_mps_sample(self):
        mps = Mock()
        mps.current_allocated_memory.return_value = 64
        stages = StageTelemetry(SimpleNamespace(mps=mps), "mps")
        self.assertEqual(stages.report()["max_sampled_torch_allocated_bytes"], 64)
        self.assertIsNone(stages.report()["cuda_device_index"])
