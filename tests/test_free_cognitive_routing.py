import os
import unittest
from unittest.mock import patch
from zoeos_integration.cognitive_transport import default_transport, LocalFallbackTransport


class FreeCognitiveRoutingTests(unittest.TestCase):
    def test_api_key_does_not_select_cloud(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fake-key"}, clear=True):
            self.assertIsInstance(default_transport(), LocalFallbackTransport)

    def test_missing_local_model_falls_back_offline(self):
        with patch.dict(os.environ, {"ZOEOS_LOCAL_LLAMA_EXECUTABLE": "/nonexistent/cli", "ZOEOS_LOCAL_LLAMA_MODEL": "/nonexistent/model.gguf"}, clear=True):
            self.assertIsInstance(default_transport(), LocalFallbackTransport)
