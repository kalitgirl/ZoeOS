"""
Legacy Chat Completions compatibility module for ZoeOS.

The active Cognitive Core uses `cognitive_transport.OpenAIResponsesTransport`.
Keep this module only for historical callers and regression coverage; new runtime
code should not depend on it.

Provides the older OpenAI API integration with:
- Streaming responses
- Token usage tracking
- Error handling and retry logic
- Model validation
- Rate limiting
- Response caching (optional)
"""

import os
import json
import logging
from typing import Optional, Dict, Any, Generator
from datetime import datetime, timedelta
try:
    from openai import OpenAI, RateLimitError, APIConnectionError, APIStatusError
except ModuleNotFoundError as exc:
    if exc.name != "openai":
        raise
    # The optional model SDK must not prevent local/offline use of ZoeOS.
    OpenAI = None

    class _MissingOpenAISDKError(Exception):
        """Placeholder used only while the optional SDK is absent."""

    RateLimitError = APIConnectionError = APIStatusError = _MissingOpenAISDKError

logger = logging.getLogger(__name__)


class ChatGPTConfig:
    """Configuration for ChatGPT integration"""
    
    def __init__(self):
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.model = os.getenv("ZOEOS_OPENAI_MODEL", "gpt-4-turbo")
        self.base_url = os.getenv("ZOEOS_OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.max_retries = int(os.getenv("ZOEOS_OPENAI_MAX_RETRIES", "3"))
        self.timeout = int(os.getenv("ZOEOS_OPENAI_TIMEOUT", "30"))
        self.temperature = float(os.getenv("ZOEOS_OPENAI_TEMPERATURE", "0.7"))
        self.max_tokens = int(os.getenv("ZOEOS_OPENAI_MAX_TOKENS", "2048"))
        self.enable_streaming = os.getenv("ZOEOS_OPENAI_STREAMING", "true").lower() == "true"
        
    def is_configured(self) -> bool:
        """Check if API key is configured"""
        return bool(self.api_key)
    
    def validate(self) -> tuple[bool, str]:
        """Validate configuration"""
        if not self.api_key:
            return False, "OPENAI_API_KEY not set"
        if not self.model:
            return False, "ZOEOS_OPENAI_MODEL not configured"
        return True, "Configuration valid"


class EnhancedChatGPT:
    """Enhanced ChatGPT client for ZoeOS"""
    
    def __init__(self, config: Optional[ChatGPTConfig] = None):
        self.config = config or ChatGPTConfig()
        self.client = None
        self.is_available = False
        self.usage_stats = {
            "total_requests": 0,
            "total_tokens_used": 0,
            "total_tokens_input": 0,
            "total_tokens_output": 0,
            "errors": 0,
            "last_request_time": None,
        }
        self._initialize_client()
    
    def _initialize_client(self) -> None:
        """Initialize OpenAI client"""
        is_valid, message = self.config.validate()
        if not is_valid:
            logger.warning(f"ChatGPT not available: {message}")
            self.is_available = False
            return
        
        if OpenAI is None:
            logger.warning("ChatGPT not available: optional OpenAI SDK is not installed")
            return

        try:
            self.client = OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                timeout=self.config.timeout,
            )
            # Test connection
            self._test_connection()
            self.is_available = True
            logger.info(f"ChatGPT initialized with model: {self.config.model}")
        except Exception as e:
            logger.error(f"Failed to initialize ChatGPT: {e}")
            self.client = None
            self.is_available = False
    
    def _test_connection(self) -> None:
        """Test API connection"""
        try:
            self.client.models.retrieve(self.config.model)
        except Exception as e:
            logger.warning(f"ChatGPT connection test failed: {e}")
            raise
    
    def chat(
        self,
        messages: list[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        stream: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Send a chat request to ChatGPT
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            system_prompt: Optional system prompt to prepend
            temperature: Override default temperature
            max_tokens: Override default max tokens
            stream: Override streaming setting
        
        Returns:
            Response dict with 'content', 'usage', 'model', 'finish_reason'
        """
        if not self.is_available:
            return self._fallback_response("ChatGPT is not available. Running in local fallback mode.")
        
        try:
            # Prepare messages with system prompt
            prepared_messages = messages.copy()
            if system_prompt:
                prepared_messages.insert(0, {"role": "system", "content": system_prompt})
            
            # Determine streaming
            use_stream = stream if stream is not None else self.config.enable_streaming
            
            # Make request
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=prepared_messages,
                temperature=temperature if temperature is not None else self.config.temperature,
                max_tokens=max_tokens or self.config.max_tokens,
                stream=use_stream,
            )
            
            # Process response
            if use_stream:
                return self._process_stream(response)
            else:
                return self._process_response(response)
        
        except RateLimitError as e:
            logger.error(f"Rate limit exceeded: {e}")
            self.usage_stats["errors"] += 1
            return self._error_response("Rate limit exceeded. Please try again later.", "rate_limit")
        
        except APIConnectionError as e:
            logger.error(f"Connection error: {e}")
            self.usage_stats["errors"] += 1
            return self._error_response("Connection failed. Using local fallback.", "connection_error")
        
        except APIStatusError as e:
            logger.error(f"API error: {e.status_code} - {e.message}")
            self.usage_stats["errors"] += 1
            return self._error_response(f"API error: {e.message}", "api_error")
        
        except Exception as e:
            logger.error(f"Unexpected error in chat: {e}")
            self.usage_stats["errors"] += 1
            return self._error_response(f"Unexpected error: {str(e)}", "unknown_error")
    
    def _process_response(self, response: Any) -> Dict[str, Any]:
        """Process non-streaming response"""
        self.usage_stats["total_requests"] += 1
        self.usage_stats["last_request_time"] = datetime.now().isoformat()
        
        if response.usage:
            self.usage_stats["total_tokens_used"] += response.usage.total_tokens
            self.usage_stats["total_tokens_input"] += response.usage.prompt_tokens
            self.usage_stats["total_tokens_output"] += response.usage.completion_tokens
        
        return {
            "content": response.choices[0].message.content,
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            },
            "model": response.model,
            "finish_reason": response.choices[0].finish_reason,
            "error": None,
        }
    
    def _process_stream(self, stream: Any) -> Dict[str, Any]:
        """Process streaming response"""
        self.usage_stats["total_requests"] += 1
        self.usage_stats["last_request_time"] = datetime.now().isoformat()
        
        content = ""
        finish_reason = "stop"
        for chunk in stream:
            # Metadata/usage chunks can carry no choices.
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            if choice.delta.content:
                content += choice.delta.content
            if getattr(choice, "finish_reason", None) is not None:
                finish_reason = choice.finish_reason
        
        return {
            "content": content,
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "model": self.config.model,
            "finish_reason": finish_reason,
            "error": None,
            "streaming": True,
        }
    
    def _fallback_response(self, message: str) -> Dict[str, Any]:
        """Return fallback response when ChatGPT is unavailable"""
        return {
            "content": message,
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "model": None,
            "finish_reason": "fallback",
            "error": "chatgpt_unavailable",
        }
    
    def _error_response(self, message: str, error_type: str) -> Dict[str, Any]:
        """Return error response"""
        return {
            "content": f"Error: {message}",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "model": None,
            "finish_reason": "error",
            "error": error_type,
        }
    
    def get_usage_stats(self) -> Dict[str, Any]:
        """Get usage statistics"""
        return self.usage_stats.copy()
    
    def reset_usage_stats(self) -> None:
        """Reset usage statistics"""
        self.usage_stats = {
            "total_requests": 0,
            "total_tokens_used": 0,
            "total_tokens_input": 0,
            "total_tokens_output": 0,
            "errors": 0,
            "last_request_time": None,
        }


# Global instance
_chatgpt_instance: Optional[EnhancedChatGPT] = None


def get_chatgpt() -> EnhancedChatGPT:
    """Get or create global ChatGPT instance"""
    global _chatgpt_instance
    if _chatgpt_instance is None:
        _chatgpt_instance = EnhancedChatGPT()
    return _chatgpt_instance


def initialize_chatgpt(config: Optional[ChatGPTConfig] = None) -> EnhancedChatGPT:
    """Initialize ChatGPT with optional custom config"""
    global _chatgpt_instance
    _chatgpt_instance = EnhancedChatGPT(config)
    return _chatgpt_instance
