# Quick Setup Guide - Enhanced ChatGPT Integration

## Installation (2 minutes)

```bash
# 1. Install dependencies
pip install openai

# 2. Set your OpenAI API key
export OPENAI_API_KEY="sk-your-key-here"

# 3. Run ZoeOS
python run_zoeos.py

# 4. Open in browser
# http://127.0.0.1:8765
```

## Configuration (Optional)

```bash
# Use a different model
export ZOEOS_OPENAI_MODEL="gpt-3.5-turbo"

# Adjust response creativity (0.0-2.0)
export ZOEOS_OPENAI_TEMPERATURE="0.5"

# Limit response length
export ZOEOS_OPENAI_MAX_TOKENS="1024"

# Disable streaming
export ZOEOS_OPENAI_STREAMING="false"
```

## Usage in Code

```python
from zoeos_integration.chatgpt_enhanced import get_chatgpt

chatgpt = get_chatgpt()

# Simple chat
response = chatgpt.chat([
    {"role": "user", "content": "Hello, Zoe!"}
])

print(response["content"])
```

## Testing

```bash
# Run all tests
python -m pytest tests/test_chatgpt_enhanced.py -v

# With coverage
python -m pytest tests/test_chatgpt_enhanced.py --cov
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "ChatGPT is not available" | Set `OPENAI_API_KEY` environment variable |
| Rate limit exceeded | Implement rate limiting or wait |
| Connection failed | Check internet connection |
| Invalid API key | Verify key at https://platform.openai.com/api-keys |

## Documentation

- Full guide: `docs/CHATGPT_INTEGRATION.md`
- Changes: `CHATGPT_INTEGRATION_CHANGES.md`
- Implementation: `IMPLEMENTATION_SUMMARY.md`

## Get Your API Key

1. Go to https://platform.openai.com/api-keys
2. Click "Create new secret key"
3. Copy the key
4. Export it: `export OPENAI_API_KEY="sk-..."`

## Done! 🎉

Your ZoeOS ChatGPT integration is ready to use.
