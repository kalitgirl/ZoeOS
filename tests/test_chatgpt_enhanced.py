"""
Tests for Enhanced ChatGPT Integration

Tests cover:
- Configuration validation
- Error handling
- Response processing
- Usage statistics
- Fallback behavior
"""

import unittest
import os
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path
from types import SimpleNamespace
import runpy
import sys
from zoeos_integration.chatgpt_enhanced import (
    ChatGPTConfig,
    EnhancedChatGPT,
    get_chatgpt,
    initialize_chatgpt,
)


class OfflineClientTestCase(unittest.TestCase):
    """Never contact a model provider, even when a test uses a dummy API key."""

    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        client = patch("zoeos_integration.chatgpt_enhanced.OpenAI")
        self.mock_client = client.start()
        self.addCleanup(client.stop)
        instance = patch("zoeos_integration.chatgpt_enhanced._chatgpt_instance", None)
        instance.start()
        self.addCleanup(instance.stop)


class TestChatGPTConfig(OfflineClientTestCase):
    """Test ChatGPTConfig"""

    def setUp(self):
        """Set up test fixtures"""
        super().setUp()
        self.original_env = os.environ.copy()

    def tearDown(self):
        """Restore environment"""
        os.environ.clear()
        os.environ.update(self.original_env)

    def test_config_defaults(self):
        """Test default configuration values"""
        # Clear API key
        os.environ.pop("OPENAI_API_KEY", None)
        config = ChatGPTConfig()

        self.assertEqual(config.model, "gpt-4-turbo")
        self.assertEqual(config.base_url, "https://api.openai.com/v1")
        self.assertEqual(config.max_retries, 3)
        self.assertEqual(config.timeout, 30)
        self.assertEqual(config.temperature, 0.7)
        self.assertEqual(config.max_tokens, 2048)
        self.assertTrue(config.enable_streaming)

    def test_config_from_env(self):
        """Test configuration from environment variables"""
        os.environ["OPENAI_API_KEY"] = "test-key"
        os.environ["ZOEOS_OPENAI_MODEL"] = "gpt-3.5-turbo"
        os.environ["ZOEOS_OPENAI_TEMPERATURE"] = "0.5"

        config = ChatGPTConfig()
        self.assertEqual(config.api_key, "test-key")
        self.assertEqual(config.model, "gpt-3.5-turbo")
        self.assertEqual(config.temperature, 0.5)

    def test_is_configured(self):
        """Test is_configured method"""
        os.environ.pop("OPENAI_API_KEY", None)
        config = ChatGPTConfig()
        self.assertFalse(config.is_configured())

        os.environ["OPENAI_API_KEY"] = "test-key"
        config = ChatGPTConfig()
        self.assertTrue(config.is_configured())

    def test_validate_missing_key(self):
        """Test validation with missing API key"""
        os.environ.pop("OPENAI_API_KEY", None)
        config = ChatGPTConfig()
        is_valid, message = config.validate()

        self.assertFalse(is_valid)
        self.assertIn("OPENAI_API_KEY", message)

    def test_validate_valid_config(self):
        """Test validation with valid configuration"""
        os.environ["OPENAI_API_KEY"] = "test-key"
        config = ChatGPTConfig()
        is_valid, message = config.validate()

        self.assertTrue(is_valid)


class TestEnhancedChatGPT(OfflineClientTestCase):
    """Test EnhancedChatGPT"""

    def setUp(self):
        """Set up test fixtures"""
        super().setUp()
        self.original_env = os.environ.copy()
        os.environ["OPENAI_API_KEY"] = "test-key-123"

    def tearDown(self):
        """Restore environment"""
        os.environ.clear()
        os.environ.update(self.original_env)

    def test_initialization_without_key(self):
        """Test initialization without API key"""
        os.environ.pop("OPENAI_API_KEY", None)
        chatgpt = EnhancedChatGPT()

        self.assertFalse(chatgpt.is_available)
        self.assertIsNone(chatgpt.client)

    def test_fallback_response(self):
        """Test fallback response when ChatGPT unavailable"""
        os.environ.pop("OPENAI_API_KEY", None)
        chatgpt = EnhancedChatGPT()

        messages = [{"role": "user", "content": "Hello"}]
        response = chatgpt.chat(messages)

        self.assertIsNotNone(response["error"])
        self.assertEqual(response["finish_reason"], "fallback")
        self.assertIn("fallback mode", response["content"].lower())

    def test_usage_stats(self):
        """Test usage statistics tracking"""
        os.environ.pop("OPENAI_API_KEY", None)
        chatgpt = EnhancedChatGPT()

        stats = chatgpt.get_usage_stats()
        self.assertEqual(stats["total_requests"], 0)
        self.assertEqual(stats["total_tokens_used"], 0)
        self.assertEqual(stats["errors"], 0)

        chatgpt.reset_usage_stats()
        stats = chatgpt.get_usage_stats()
        self.assertEqual(stats["total_requests"], 0)


    def test_zero_temperature_is_not_replaced_by_default(self):
        chatgpt = EnhancedChatGPT()
        chatgpt._process_response = Mock(return_value={"ok": True})
        chatgpt.chat([{"role": "user", "content": "fixture"}], temperature=0.0, stream=False)
        self.assertEqual(self.mock_client.return_value.chat.completions.create.call_args.kwargs["temperature"], 0.0)

    def test_stream_ignores_empty_choices_and_retains_finish_reason(self):
        chatgpt = EnhancedChatGPT()
        chunks = [
            SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="hello"), finish_reason=None)]),
            SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None), finish_reason="length")]),
            SimpleNamespace(choices=[]),
        ]
        result = chatgpt._process_stream(iter(chunks))
        self.assertEqual(result["content"], "hello")
        self.assertEqual(result["finish_reason"], "length")
        self.assertIsNone(result["error"])

    def test_failed_initialization_releases_unusable_client(self):
        self.mock_client.return_value.models.retrieve.side_effect = RuntimeError("offline fixture")
        chatgpt = EnhancedChatGPT()
        self.assertFalse(chatgpt.is_available)
        self.assertIsNone(chatgpt.client)

    def test_missing_optional_sdk_keeps_local_fallback_importable(self):
        path = Path(__file__).resolve().parents[1] / "zoeos_integration/chatgpt_enhanced.py"
        with patch.dict(sys.modules, {"openai": None}):
            module = runpy.run_path(str(path))
        client = module["EnhancedChatGPT"]()
        self.assertFalse(client.is_available)
        self.assertIsNone(client.client)
        self.assertEqual(client.chat([{"role": "user", "content": "fixture"}])["finish_reason"], "fallback")


class TestGlobalInstance(OfflineClientTestCase):
    """Test global ChatGPT instance"""

    def setUp(self):
        """Set up test fixtures"""
        super().setUp()
        self.original_env = os.environ.copy()

    def tearDown(self):
        """Restore environment"""
        os.environ.clear()
        os.environ.update(self.original_env)

    def test_get_chatgpt_singleton(self):
        """Test that get_chatgpt returns singleton"""
        os.environ["OPENAI_API_KEY"] = "test-key"
        instance1 = get_chatgpt()
        instance2 = get_chatgpt()

        self.assertIs(instance1, instance2)

    def test_initialize_chatgpt(self):
        """Test initialize_chatgpt creates new instance"""
        os.environ["OPENAI_API_KEY"] = "test-key"
        config = ChatGPTConfig()
        instance = initialize_chatgpt(config)

        self.assertIsNotNone(instance)
        self.assertIsInstance(instance, EnhancedChatGPT)


if __name__ == "__main__":
    unittest.main()
