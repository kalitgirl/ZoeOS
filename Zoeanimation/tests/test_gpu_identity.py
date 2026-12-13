import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

from Zoeanimation.gpu_identity import GPUIdentity, verify_gpu_identity
from Zoeanimation.runtime_selection import RuntimeSelection


class GPUIdentityTests(unittest.TestCase):
    def setUp(self):
        self.identity = GPUIdentity('cuda', 1, '12345678-1234-1234-1234-123456789abc', 'fixture')
        self.selection = RuntimeSelection('cuda', 'fp16', 1)
        self.torch = SimpleNamespace(__version__='fixture', version=SimpleNamespace(hip=None), cuda=Mock())
        self.torch.cuda.is_available.return_value = True
        self.torch.cuda.current_device.return_value = 1
        self.torch.cuda.get_device_properties.return_value = SimpleNamespace(uuid=self.identity.device_uuid)

    def test_worker_uuid_match(self):
        verify_gpu_identity(self.torch, self.selection, self.identity)
        self.torch.cuda.get_device_properties.assert_called_once_with(1)

    def test_worker_changes_rejected(self):
        for identity in (replace(self.identity, device_uuid='22345678-1234-1234-1234-123456789abc'),
                         replace(self.identity, torch_version='other'), replace(self.identity, device_index=0),
                         replace(self.identity, backend='rocm')):
            with self.subTest(identity=identity), self.assertRaises(RuntimeError):
                verify_gpu_identity(self.torch, self.selection, identity)
        self.torch.cuda.current_device.return_value = 0
        with self.assertRaises(RuntimeError):
            verify_gpu_identity(self.torch, self.selection, self.identity)

    def test_invalid_uuid(self):
        for value in ('invalid', '00000000-0000-0000-0000-000000000000', None):
            with self.assertRaises(ValueError):
                replace(self.identity, device_uuid=value)
