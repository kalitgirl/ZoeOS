import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.host_inventory import inspect_local_inventory


class HostInventoryTests(unittest.TestCase):
    def test_cpu_and_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            report = inspect_local_inventory(Path(directory))
        self.assertEqual(report.inventory.backend, "cpu")
        self.assertIsNotNone(report.inventory.free_storage_bytes)
        self.assertIsNone(report.inventory.precisions)

    def test_missing_root_and_ram(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("Zoeanimation.host_inventory._available_ram", return_value=None):
                report = inspect_local_inventory(Path(directory) / "missing")
        self.assertIsNone(report.inventory.free_storage_bytes)
        self.assertIsNone(report.inventory.free_ram_bytes)

    def test_accelerator_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("Zoeanimation.host_inventory._cuda_memory") as probe:
                report = inspect_local_inventory(Path(directory), backend="cuda")
            probe.assert_not_called()
        self.assertIsNone(report.inventory.backend)
        self.assertIsNone(report.inventory.free_vram_bytes)

    def test_selected_gpu_and_rocm_distinction(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("Zoeanimation.host_inventory._cuda_memory", return_value=("rocm", 123)) as probe:
                report = inspect_local_inventory(Path(directory), backend="cuda",
                                                 device_index=2, probe_accelerator=True)
            probe.assert_called_once_with(2)
        self.assertEqual(report.inventory.backend, "rocm")
        self.assertEqual(report.inventory.free_vram_bytes, 123)
        self.assertEqual(report.device_index, 2)
        self.assertIsNone(report.inventory.precisions)

    def test_mps_unified_memory_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("Zoeanimation.host_inventory._mps_backend", return_value="mps"):
                report = inspect_local_inventory(Path(directory), backend="mps",
                                                 probe_accelerator=True)
        self.assertEqual(report.inventory.backend, "mps")
        self.assertIsNone(report.inventory.free_vram_bytes)

    def test_invalid_selection(self):
        for kwargs in ({"backend": "remote"}, {"device_index": True},
                       {"device_index": -1}, {"probe_accelerator": "yes"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                inspect_local_inventory(Path("."), **kwargs)


if __name__ == "__main__":
    unittest.main()
