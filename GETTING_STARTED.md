# Getting Started with Enhanced ChatGPT Integration

## What This Does

The enhanced ChatGPT integration adds powerful AI capabilities to ZoeOS with:

✅ Real-time streaming responses  
✅ Automatic error handling and fallback modes  
✅ Token usage tracking and cost monitoring  
✅ Flexible configuration via environment variables  
✅ Comprehensive testing and validation  
✅ Production-ready reliability  

## Installation

### Step 1: Install OpenAI Package

```bash
pip install openai
```

### Step 2: Get Your API Key

1. Visit https://platform.openai.com/api-keys
2. Create a new API key
3. Copy it (you won't see it again!)

### Step 3: Set Environment Variable

```bash
export OPENAI_API_KEY="sk-your-key-here"
```

### Step 4: Run ZoeOS

```bash
python run_zoeos.py
```

## Basic Usage

```python
from zoeos_integration.chatgpt_enhanced import get_chatgpt

# Get the ChatGPT client
chatgpt = get_chatgpt()

# Send a message
messages = [{"role": "user", "content": "What is machine learning?"}]
response = chatgpt.chat(messages)

# Use the response
print(response["content"])  # The AI's answer
print(response["usage"])     # Token usage
```

## With System Prompt

```python
response = chatgpt.chat(
    messages=[{"role": "user", "content": "Tell me a joke"}],
    system_prompt="You are Zoe, a funny AI assistant"
)

print(response["content"])
```

## Advanced Configuration

```bash
# Use a specific model
export ZOEOS_OPENAI_MODEL="gpt-4-turbo"

# Adjust creativity (0.0 = focused, 2.0 = creative)
export ZOEOS_OPENAI_TEMPERATURE="0.7"

# Limit response length
export ZOEOS_OPENAI_MAX_TOKENS="2048"

# Use without streaming
export ZOEOS_OPENAI_STREAMING="false"

# Then run
python run_zoeos.py
```

## Monitoring Usage

```python
from zoeos_integration.chatgpt_enhanced import get_chatgpt

chatgpt = get_chatgpt()

# ... send some messages ...

# Check usage statistics
stats = chatgpt.get_usage_stats()
print(f"Requests made: {stats['total_requests']}")
print(f"Tokens used: {stats['total_tokens_used']}")
print(f"Errors: {stats['errors']}")

# Estimate cost (example: $0.0005 per 1K tokens)
cost = stats['total_tokens_used'] * 0.0005
print(f"Estimated cost: ${cost:.4f}")
```

## Error Handling

The integration handles errors gracefully:

```python
response = chatgpt.chat(messages)

if response["error"]:
    if response["error"] == "rate_limit":
        print("Rate limited - try again later")
    elif response["error"] == "connection_error":
        print("Connection failed - check your internet")
    elif response["error"] == "chatgpt_unavailable":
        print("ChatGPT not configured - using fallback")
else:
    print(f"Success! Response: {response['content']}")
```

## Response Format

Every response includes:

```python
{
    "content": "The AI response text",
    "usage": {
        "prompt_tokens": 10,
        "completion_tokens": 50,
        "total_tokens": 60
    },
    "model": "gpt-4-turbo",
    "finish_reason": "stop",  # how it ended
    "error": None,  # error type if failed
    "streaming": False  # was it streamed?
}
```

## Testing Your Setup

```bash
# Run unit tests
python -m pytest tests/test_chatgpt_enhanced.py -v

# Test with coverage
python -m pytest tests/test_chatgpt_enhanced.py --cov
```

## Common Issues

### "ChatGPT is not available"

**Problem**: You haven't set the API key

**Solution**:
```bash
export OPENAI_API_KEY="sk-your-key"
python run_zoeos.py
```

### "Rate limit exceeded"

**Problem**: Too many requests too quickly

**Solution**: Wait a moment before sending more requests, or implement rate limiting

### "Invalid API key"

**Problem**: Your API key is wrong or expired

**Solution**:
1. Go to https://platform.openai.com/api-keys
2. Check if your key is still active
3. Create a new key if needed
4. Update your environment variable

### "Connection failed"

**Problem**: Can't reach OpenAI servers

**Solution**:
1. Check your internet connection
2. Check OpenAI status: https://status.openai.com
3. Try again in a moment

## Next Steps

1. ✅ Set up your API key
2. ✅ Install the package
3. ✅ Test basic usage
4. ✅ Check the full documentation: `docs/CHATGPT_INTEGRATION.md`
5. ✅ Monitor your usage and costs
6. ✅ Deploy to production

## Security Tips

⚠️ **Never commit your API key to version control**

```bash
# Good - use environment variables
export OPENAI_API_KEY="sk-..."

# Bad - hardcoded in code
api_key = "sk-..."
```

## Cost Management

```python
# Monitor costs
stats = chatgpt.get_usage_stats()

# GPT-4 Turbo: $0.01/$0.03 per 1K input/output tokens
# GPT-3.5 Turbo: $0.0005/$0.0015 per 1K input/output tokens

input_tokens = stats['total_tokens_input']
output_tokens = stats['total_tokens_output']

# For GPT-4 Turbo
cost = (input_tokens * 0.01 + output_tokens * 0.03) / 1000
print(f"Estimated cost: ${cost:.4f}")
```

## Support

- 📖 Full Documentation: `docs/CHATGPT_INTEGRATION.md`
- 🔧 Implementation Details: `IMPLEMENTATION_SUMMARY.md`
- 📝 Changes Made: `CHATGPT_INTEGRATION_CHANGES.md`
- 🆘 OpenAI Help: https://help.openai.com

---

**Ready to go!** 🚀 Start using ChatGPT with ZoeOS now.
