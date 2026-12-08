import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from Zoeanimation.runtime_selection import RuntimeSelection, select_runtime


class RuntimeSelectionTests(unittest.TestCase):
    def fake_torch(self, hip=None):
        cuda = Mock()
        cuda.is_available.return_value = True
        cuda.device_count.return_value = 2
        cuda.current_device.return_value = 0
        cuda.is_bf16_supported.return_value = True
        return SimpleNamespace(cuda=cuda, version=SimpleNamespace(hip=hip),
                               backends=SimpleNamespace(mps=Mock(is_available=lambda: True)),
                               float32='fp32', float16='fp16', bfloat16='bf16')

    def test_explicit_precision_not_auto_selected(self):
        torch = self.fake_torch()
        self.assertEqual(select_runtime(torch, RuntimeSelection('cuda', 'fp16', 0)), 'fp16')
        torch.cuda.is_bf16_supported.assert_not_called()
        torch.cuda.set_device.assert_not_called()
        self.assertEqual(select_runtime(torch, RuntimeSelection('cpu', 'fp32')), 'fp32')
        self.assertEqual(select_runtime(torch, RuntimeSelection('mps', 'fp16')), 'fp16')

    def test_rocm_mismatch_rejected(self):
        torch = self.fake_torch('fixture')
        self.assertEqual(select_runtime(torch, RuntimeSelection('rocm', 'bf16', 0)), 'bf16')
        with self.assertRaisesRegex(RuntimeError, 'backend mismatch'):
            select_runtime(torch, RuntimeSelection('cuda', 'bf16', 0))

    def test_bind_only_with_explicit_request(self):
        torch = self.fake_torch()
        with self.assertRaisesRegex(RuntimeError, 'device mismatch'):
            select_runtime(torch, RuntimeSelection('cuda', 'fp32', 1))
        torch.cuda.current_device.return_value = 1
        self.assertEqual(select_runtime(torch, RuntimeSelection('cuda', 'fp32', 1), bind_device=True), 'fp32')
        torch.cuda.set_device.assert_called_once_with(1)

    def test_unsupported_precision_or_device(self):
        torch = self.fake_torch()
        torch.cuda.is_bf16_supported.return_value = False
        with self.assertRaisesRegex(RuntimeError, 'BF16'):
            select_runtime(torch, RuntimeSelection('cuda', 'bf16', 0))
        with self.assertRaises(RuntimeError):
            select_runtime(torch, RuntimeSelection('cuda', 'fp16', 2))
        for args in [('cpu', 'fp16', None), ('mps', 'bf16', None), ('cuda', 'fp16', True), ('rocm', 'fp16', None)]:
            with self.assertRaises(ValueError):
                RuntimeSelection(*args)

    def test_unavailable_metal(self):
        torch = self.fake_torch()
        torch.backends.mps.is_available = lambda: False
        with self.assertRaisesRegex(RuntimeError, 'Metal'):
            select_runtime(torch, RuntimeSelection('mps', 'fp32'))
