import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from zoeos_integration.local_gguf_transport import LocalGGUFTransport


class LocalGGUFTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'fixture.gguf'
        self.path.write_bytes(b'GGUF synthetic fixture, not model weights')
        self.digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.model = Mock()
        self.model.create_chat_completion.return_value = {'choices': [
            {'finish_reason': 'stop', 'message': {'content': 'Hello'}}]}
        self.loader = Mock(return_value=self.model)
        p = patch.dict(sys.modules, {'llama_cpp': Mock(Llama=self.loader)})
        p.start()
        self.addCleanup(p.stop)
        self.transport = LocalGGUFTransport(self.path, self.digest, chat_format='chatml')

    def generate(self, messages=None):
        return self.transport.generate(messages if messages is not None else [
            {'role': 'user', 'content': 'Hi'}], instructions='Identity')

    def test_local_load_and_reuse(self):
        self.assertFalse(self.transport.configured)
        for _ in range(2):
            self.assertEqual(self.generate().text, 'Hello')
        self.loader.assert_called_once_with(model_path=str(self.path), chat_format='chatml',
                                          n_ctx=4096, n_gpu_layers=0, verbose=False)
        self.assertTrue(self.transport.health()['weights_verified_and_loaded'])
        self.model.create_chat_completion.assert_called_with(messages=[
            {'role': 'system', 'content': 'Identity'}, {'role': 'user', 'content': 'Hi'}],
            max_tokens=256, stream=False, temperature=0.2)

    def test_tampered_weights_refused(self):
        self.path.write_bytes(b'GGUF altered')
        self.assertFalse(self.generate().ok)
        self.loader.assert_not_called()

    def test_changed_cached_weights_refused(self):
        self.assertTrue(self.generate().ok)
        self.path.write_bytes(b'GGUF altered')
        self.assertFalse(self.generate().ok)
        self.assertFalse(self.transport.configured)
        self.loader.assert_called_once()

    def test_attachment_and_tool_inputs_refused(self):
        for row in ({'role': 'tool', 'content': 'data'},
                    {'role': 'user', 'content': 'hi', 'attachments': ['file']},
                    {'role': 'user', 'content': [{'type': 'input_text'}]}):
            self.assertFalse(self.generate([row]).ok)
        self.loader.assert_not_called()

    def test_incomplete_and_tool_output_refused(self):
        for choice in ({'finish_reason': 'length', 'message': {'content': 'partial'}},
                       {'finish_reason': 'stop', 'message': {'content': 'x', 'tool_calls': [{}]}}):
            self.model.create_chat_completion.return_value = {'choices': [choice]}
            self.assertFalse(self.generate().ok)
            self.assertFalse(self.transport.configured)

    def test_busy_rejects_without_loading(self):
        with self.transport._lock:
            self.assertEqual(self.generate().error, 'local_model_busy')
        self.loader.assert_not_called()

    def test_missing_runtime_and_recovery(self):
        with patch.dict(sys.modules, {'llama_cpp': None}):
            self.assertFalse(self.generate().ok)
        self.assertTrue(self.generate().ok)

    def test_configuration_limits(self):
        for kwargs in ({'chat_format': 'unknown'}, {'chat_format': 'chatml', 'n_ctx': True},
                       {'chat_format': 'chatml', 'max_tokens': 5000}):
            with self.assertRaises(ValueError):
                LocalGGUFTransport(self.path, self.digest, **kwargs)
