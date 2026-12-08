import unittest
from unittest.mock import patch
from zoeos_integration.memory_backend import configured_encoder


class BackendTests(unittest.TestCase):
    @patch("zoeos_integration.memory_backend.LocalEmbeddings")
    def test_disabled(self, loader):
        self.assertEqual(configured_encoder(None), (None,"disabled"))
        loader.assert_not_called()

    @patch("zoeos_integration.memory_backend.LocalEmbeddings")
    def test_ready(self, loader):
        self.assertEqual(configured_encoder("/local/model"), (loader.return_value,"ready"))
        loader.return_value.encode.assert_called_once_with("local readiness probe")

    @patch("zoeos_integration.memory_backend.LocalEmbeddings")
    def test_failed_probe(self, loader):
        loader.return_value.encode.side_effect = RuntimeError()
        self.assertEqual(configured_encoder("/local/model"), (None,"unavailable"))
