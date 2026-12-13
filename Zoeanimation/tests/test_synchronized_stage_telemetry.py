import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Zoeanimation.execution_telemetry import StageTelemetry


class SynchronizedStageTests(unittest.TestCase):
    def test_cuda_synchronizes_before_each_timed_boundary(self):
        cuda = Mock()
        cuda.current_device.return_value = 1
        cuda.memory_allocated.return_value = 64
        clock = Mock(side_effect=[0, 100, 1_000_000_100, 1_100_000_100,
                                  3_100_000_100, 3_200_000_100])
        order = Mock()
        order.attach_mock(cuda.synchronize, "sync")
        order.attach_mock(clock, "clock")
        with patch("Zoeanimation.execution_telemetry.perf_counter_ns", clock), patch(
            "Zoeanimation.execution_telemetry._current_rss_bytes", return_value=None
        ):
            stages = StageTelemetry(SimpleNamespace(cuda=cuda), "cuda", synchronize_accelerator=True)
            stages.mark("model_loading")
            stages.mark("inference")
        self.assertEqual([c[0] for c in order.mock_calls],
                         ["sync", "clock", "clock", "sync", "clock", "clock",
                          "sync", "clock", "clock"])
        report = stages.report()
        self.assertEqual(report["stage_host_wall_seconds"], {"model_loading": 1., "inference": 2.})
        self.assertTrue(report["accelerator_synchronized"])
        self.assertFalse(report["kernel_only_timing"])
        self.assertEqual(report["stage_timing_scope"], "device_synchronized_host_wall")
        cuda.reset_peak_memory_stats.assert_not_called()

    def test_mps_synchronization(self):
        mps = Mock()
        stages = StageTelemetry(SimpleNamespace(mps=mps), "mps", synchronize_accelerator=True)
        stages.mark("inference")
        self.assertEqual(mps.synchronize.call_count, 2)
        self.assertTrue(stages.report()["accelerator_synchronized"])

    def test_cpu_is_not_accelerator_synchronized(self):
        torch = Mock()
        stages = StageTelemetry(torch, "cpu", synchronize_accelerator=True)
        stages.mark("inference")
        self.assertFalse(stages.report()["accelerator_synchronized"])
        self.assertEqual(torch.mock_calls, [])

    def test_changed_cuda_device_fails_closed(self):
        cuda = Mock()
        cuda.current_device.return_value = 0
        stages = StageTelemetry(SimpleNamespace(cuda=cuda), "cuda", synchronize_accelerator=True)
        cuda.current_device.return_value = 1
        with self.assertRaises(RuntimeError):
            stages.mark("inference")
        self.assertNotIn("inference", stages.report()["stage_host_wall_seconds"])

    def test_sync_error_is_not_a_successful_timing(self):
        mps = Mock()
        stages = StageTelemetry(SimpleNamespace(mps=mps), "mps", synchronize_accelerator=True)
        mps.synchronize.side_effect = RuntimeError("device error")
        with self.assertRaises(RuntimeError):
            stages.mark("inference")
        self.assertNotIn("inference", stages.report()["stage_host_wall_seconds"])
