> **Legacy documentation.** This file describes the historical `chatgpt_enhanced.py`
> Chat Completions integration. The active ZoeOS Cognitive Core uses
> `zoeos_integration/cognitive_transport.py` and the Responses API. See
> `docs/architecture/COGNITIVE_CHAT.md` and `QUICK_SETUP.md` for current
> model and configuration guidance.

# Enhanced ChatGPT Integration for ZoeOS

## Overview

This document describes the enhanced ChatGPT integration module for ZoeOS v0.14+. The module provides robust OpenAI API integration with error handling, streaming support, usage tracking, and comprehensive fallback behavior.

## Features

- **Streaming Support**: Real-time text generation with streaming responses
- **Error Handling**: Comprehensive error handling with retry logic and fallback modes
- **Usage Statistics**: Track token usage and API request metrics
- **Configuration Management**: Environment-based configuration with sensible defaults
- **Connection Testing**: Automatic API connectivity validation
- **Rate Limiting**: Graceful handling of API rate limits
- **Model Flexibility**: Support for multiple OpenAI models and custom base URLs

## Installation

### Prerequisites

- Python 3.10+
- ZoeOS v0.14 or later
- OpenAI Python SDK

### Setup

```bash
pip install openai
```

## Configuration

### Environment Variables

Configure ChatGPT integration using environment variables:

```bash
# Required: Your OpenAI API key
export OPENAI_API_KEY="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"

# Optional: OpenAI model (default: gpt-4-turbo)
export ZOEOS_OPENAI_MODEL="gpt-6-Luna"

# Optional: Custom API base URL (default: https://api.openai.com/v1)
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"

# Optional: Response temperature (default: 0.7)
export ZOEOS_OPENAI_TEMPERATURE="0.7"

# Optional: Max tokens per response (default: 2048)
export ZOEOS_OPENAI_MAX_TOKENS="2048"

# Optional: Enable streaming responses (default: true)
export ZOEOS_OPENAI_STREAMING="true"

# Optional: API timeout in seconds (default: 30)
export ZOEOS_OPENAI_TIMEOUT="30"

# Optional: Max retry attempts (default: 3)
export ZOEOS_OPENAI_MAX_RETRIES="5"
```

### Running ZoeOS with ChatGPT

```bash
export OPENAI_API_KEY="your-api-key-here"
python run_zoeos.py
```

## Usage

### Basic Chat

```python
from zoeos_integration.chatgpt_enhanced import get_chatgpt

# Get global ChatGPT instance
chatgpt = get_chatgpt()

# Send a message
messages = [
    {"role": "user", "content": "Hello, Zoe!"}
]

response = chatgpt.chat(messages)
print(response["content"])
```

### With System Prompt

```python
response = chatgpt.chat(
    messages=[{"role": "user", "content": "What is AI?"}],
    system_prompt="You are Zoe, a helpful AI assistant in ZoeOS."
)
print(response["content"])
```

### Custom Configuration

```python
from zoeos_integration.chatgpt_enhanced import ChatGPTConfig, initialize_chatgpt

config = ChatGPTConfig()
config.temperature = 0.5
config.max_tokens = 1024

chatgpt = initialize_chatgpt(config)
```

### Streaming Responses

```python
# Enable streaming for real-time output
response = chatgpt.chat(
    messages=[{"role": "assistant", "content": "Tell me a story"}],
    stream=True
)

if response.get("streaming"):
    print("Streamed response received")
```

### Usage Statistics

```python
# Get usage statistics
stats = chatgpt.get_usage_stats()
print(f"Total requests: {stats['total_requests']}")
print(f"Total tokens used: {stats['total_tokens_used']}")
print(f"Errors: {stats['errors']}")

# Reset statistics
chatgpt.reset_usage_stats()
```

## Response Format

All responses follow a consistent format:

```python
{
    "content": "Response text from ChatGPT",
    "usage": {
        "prompt_tokens": 10,
        "completion_tokens": 20,
        "total_tokens": 30
    },
    "model": "gpt-4-turbo",
    "finish_reason": "stop",  # or "error", "fallback"
    "error": None,  # or error type if applicable
    "streaming": False  # True if streamed
}
```

### Response Fields

- **content**: The generated response text or error message
- **usage**: Token usage breakdown
- **model**: The model used for the request
- **finish_reason**: Why the response ended ("stop", "error", "fallback")
- **error**: Error type if applicable (None if successful)
- **streaming**: Whether response was streamed

## Error Handling

The module handles various error scenarios gracefully:

### Rate Limiting

When API rate limits are exceeded:

```python
response = chatgpt.chat(messages)
if response["error"] == "rate_limit":
    print("Rate limited. Please try again later.")
```

### Connection Errors

When API connection fails:

```python
response = chatgpt.chat(messages)
if response["error"] == "connection_error":
    print("Connection failed. Using local fallback.")
```

### API Errors

For API-level errors:

```python
response = chatgpt.chat(messages)
if response["error"] == "api_error":
    print(f"API error: {response['content']}")
```

### Fallback Mode

When ChatGPT is not configured:

```python
# Without OPENAI_API_KEY set
response = chatgpt.chat(messages)
if response["error"] == "chatgpt_unavailable":
    print(response["content"])
    # Output: "ChatGPT is not available. Running in local fallback mode."
```

## Integration with ZoeOS Cognitive Core

The enhanced ChatGPT module integrates with ZoeOS's Cognitive Core through the `POST /api/chat` endpoint:

```python
# In zoeos_ui/server.py
from zoeos_integration.chatgpt_enhanced import get_chatgpt

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.json
    chatgpt = get_chatgpt()
    
    response = chatgpt.chat(
        messages=data.get("messages", []),
        system_prompt=data.get("system_prompt"),
    )
    
    return jsonify(response)
```

## Testing

Run the test suite:

```bash
python -m pytest tests/test_chatgpt_enhanced.py -v
```

Run with coverage:

```bash
python -m pytest tests/test_chatgpt_enhanced.py --cov=zoeos_integration.chatgpt_enhanced --cov-report=html
```

## Performance Considerations

### Token Usage

Monitor token usage to manage API costs:

```python
stats = chatgpt.get_usage_stats()
estimated_cost = stats['total_tokens_used'] * 0.0005  # Example: $0.0005 per 1K tokens
print(f"Estimated cost: ${estimated_cost:.4f}")
```

### Caching

For frequently asked questions, consider implementing response caching:

```python
from functools import lru_cache

@lru_cache(maxsize=128)
def cached_chat(query: str):
    chatgpt = get_chatgpt()
    messages = [{"role": "user", "content": query}]
    return chatgpt.chat(messages)["content"]
```

### Rate Limiting

Implement client-side rate limiting to stay within API quotas:

```python
import time
from datetime import datetime, timedelta

class RateLimiter:
    def __init__(self, max_requests=60, window_seconds=60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = []
    
    def is_allowed(self):
        now = datetime.now()
        self.requests = [
            t for t in self.requests 
            if now - t < timedelta(seconds=self.window_seconds)
        ]
        
        if len(self.requests) < self.max_requests:
            self.requests.append(now)
            return True
        return False
```

## Troubleshooting

### "ChatGPT is not available"

**Cause**: `OPENAI_API_KEY` not set
**Solution**: Set the environment variable before running ZoeOS

```bash
export OPENAI_API_KEY="your-key"
python run_zoeos.py
```

### "Rate limit exceeded"

**Cause**: Too many API requests
**Solution**: Implement rate limiting or wait before retrying

### "Connection failed"

**Cause**: Network issues or API unreachable
**Solution**: Check internet connection and API status

### "Invalid API key"

**Cause**: Incorrect or expired API key
**Solution**: Verify your OpenAI API key at https://platform.openai.com/api-keys

## Security

- **Never commit API keys** to version control
- **Use environment variables** for sensitive configuration
- **Rotate API keys regularly** in production
- **Monitor usage** for unusual patterns
- **Use read-only API keys** when possible

## Support

For issues or questions:

1. Check the troubleshooting section above
2. Review error messages and logs
3. Check usage statistics with `get_usage_stats()`
4. Review OpenAI documentation: https://platform.openai.com/docs

## License

This module is part of ZoeOS and follows the same license.

## Changelog

### v0.14.0

- Initial enhanced ChatGPT integration
- Streaming response support
- Error handling and fallback modes
- Usage statistics tracking
- Comprehensive test suite
- GitHub Actions CI/CD workflow
