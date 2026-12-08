import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Zoeanimation.device_inventory import inspect_device
from Zoeanimation.host_inventory import HostInventoryReport
from Zoeanimation.resource_budget import Inventory
from Zoeanimation.runtime_selection import RuntimeSelection


class DeviceInventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.torch = SimpleNamespace(__version__='fixture', cuda=Mock(), mps=Mock())
        self.torch.cuda.get_device_properties.return_value = SimpleNamespace(uuid='12345678-1234-1234-1234-123456789abc')
        self.torch.mps.recommended_max_memory.return_value = 500
        self.torch.mps.driver_allocated_memory.return_value = 100
        self.torch.mps.current_allocated_memory.return_value = 50

    def inspect(self, selection, *, confirm=True, precision_status='passed', observed_backend=None):
        host = HostInventoryReport(Inventory(observed_backend or selection.backend, None, None, 1000, 2000),
                                   str(self.root), selection.device_index, ())
        result = {'scope': 'tiny_tensor_operations_only', 'backend': selection.backend,
                  'device_index': selection.device_index, 'torch_version': 'fixture',
                  'results': {selection.precision: precision_status}}
        with patch.dict('sys.modules', {'torch': self.torch}), patch(
            'Zoeanimation.device_inventory.inspect_local_inventory', return_value=host), patch(
            'Zoeanimation.device_inventory.probe_precision', return_value=result) as probe:
            report = inspect_device(self.root, selection, confirm=confirm)
            if not confirm:
                probe.assert_not_called()
            return report

    def test_no_consent_no_probe(self):
        report = self.inspect(RuntimeSelection('cuda', 'fp16', 1), confirm=False)
        self.assertEqual(report['status'], 'not_tested')
        self.torch.cuda.get_device_properties.assert_not_called()

    def test_device_bound_precision(self):
        report = self.inspect(RuntimeSelection('cuda', 'fp16', 1))
        self.assertEqual(report['status'], 'selected_precision_diagnostic_passed')
        self.assertEqual(report['host'].inventory.precisions, frozenset({'fp16'}))
        self.assertEqual(report['device_uuid'], '12345678-1234-1234-1234-123456789abc')
        self.assertFalse(report['generation_ready'])
        self.assertEqual([c.args for c in self.torch.cuda.get_device_properties.call_args_list], [(1,), (1,)])

    def test_identity_changes_and_missing_uuid(self):
        for values in (['12345678-1234-1234-1234-123456789abc', '22345678-1234-1234-1234-123456789abc'], [None, None]):
            self.torch.cuda.get_device_properties.side_effect = [SimpleNamespace(uuid=v) for v in values]
            report = self.inspect(RuntimeSelection('rocm', 'fp16', 0))
            self.assertEqual(report['status'], 'device_identity_unverified')
            self.assertIsNone(report['host'].inventory.precisions)

    def test_failed_precision_and_backend_mismatch(self):
        selection = RuntimeSelection('cuda', 'bf16', 0)
        for kwargs in ({'precision_status': 'failed'}, {'observed_backend': 'rocm'}):
            report = self.inspect(selection, **kwargs)
            self.assertEqual(report['status'], 'needs_validation')
            self.assertIsNone(report['host'].inventory.precisions)

    def test_metal_does_not_claim_free_vram(self):
        report = self.inspect(RuntimeSelection('mps', 'fp16'))
        self.assertEqual(report['metal_memory']['recommended_working_set_bytes'], 500)
        self.assertEqual(report['metal_memory']['driver_allocated_bytes'], 100)
        self.assertIsNone(report['metal_memory']['free_vram_bytes'])
        self.assertIsNone(report['host'].inventory.free_vram_bytes)
        self.assertFalse(report['physical_resources_reserved'])

    def test_invalid_consent(self):
        with self.assertRaises(ValueError):
            inspect_device(self.root, RuntimeSelection('cpu', 'fp32'), confirm=1)
