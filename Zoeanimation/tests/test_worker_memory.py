import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Zoeanimation.worker_memory import WorkerMemory


class WorkerMemoryTests(unittest.TestCase):
    def cuda(self):
        cuda = Mock()
        cuda.is_available.return_value = True
        cuda.current_device.return_value = 2
        cuda.memory_allocated.return_value = 10
        cuda.max_memory_allocated.return_value = 80
        cuda.max_memory_reserved.return_value = 100
        return cuda

    def test_cuda_peaks_and_order(self):
        cuda = self.cuda()
        probe = WorkerMemory("cuda", SimpleNamespace(cuda=cuda))
        report = probe.finish()
        cuda.reset_peak_memory_stats.assert_called_once_with(2)
        self.assertEqual(cuda.synchronize.call_count, 2)
        self.assertEqual(report["cuda_peak_allocated_bytes"], 80)
        self.assertEqual(report["cuda_peak_reserved_bytes"], 100)
        self.assertEqual(report["cuda_baseline_allocated_bytes"], 10)
        self.assertTrue(report["end_device_synchronized"])
        self.assertFalse(report["generation_ready"])

    def test_non_cuda_no_allocator_claim(self):
        for backend in ("cpu", "mps"):
            torch = Mock()
            with patch("Zoeanimation.worker_memory._process_rss_high_water_bytes", return_value=4096):
                report = WorkerMemory(backend, torch).finish()
            self.assertEqual(torch.mock_calls, [])
            self.assertEqual(report["worker_process_lifetime_peak_rss_bytes"], 4096)
            self.assertIsNone(report["cuda_peak_allocated_bytes"])
            self.assertFalse(report["allocator_peak_counters_reset"])

    def test_failed_reset(self):
        cuda = self.cuda()
        cuda.reset_peak_memory_stats.side_effect = RuntimeError("failed")
        report = WorkerMemory("cuda", SimpleNamespace(cuda=cuda)).finish()
        self.assertFalse(report["allocator_peak_counters_reset"])
        self.assertEqual(report["measurement_error"], "allocator_setup_failed")
        cuda.max_memory_allocated.assert_not_called()

    def test_device_change(self):
        cuda = self.cuda()
        probe = WorkerMemory("cuda", SimpleNamespace(cuda=cuda))
        cuda.current_device.return_value = 3
        report = probe.finish()
        self.assertIsNone(report["cuda_peak_allocated_bytes"])
        self.assertEqual(report["measurement_error"], "allocator_read_failed")
        cuda.max_memory_allocated.assert_not_called()

    def test_invalid_peaks(self):
        cuda = self.cuda()
        cuda.max_memory_reserved.return_value = 5
        report = WorkerMemory("cuda", SimpleNamespace(cuda=cuda)).finish()
        self.assertIsNone(report["cuda_peak_allocated_bytes"])
        self.assertIsNone(report["cuda_peak_reserved_bytes"])
        self.assertEqual(report["measurement_error"], "allocator_read_failed")
