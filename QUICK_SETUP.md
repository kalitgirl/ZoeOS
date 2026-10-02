# Quick Setup - ZoeOS Cognitive Core

ZoeOS uses a server-side OpenAI Responses API transport. The active runtime does
not require the OpenAI Python SDK.

## Start ZoeOS

```bash
export OPENAI_API_KEY="your-key"
python run_zoeos.py
```

Open `http://127.0.0.1:8765`.

Without `OPENAI_API_KEY`, ZoeOS still launches in truthful local fallback mode.

## Optional model settings

```bash
export ZOEOS_OPENAI_MODEL="gpt-6-luna"
export ZOEOS_OPENAI_REASONING_EFFORT="low"
export ZOEOS_OPENAI_VERBOSITY="low"
export ZOEOS_OPENAI_MAX_OUTPUT_TOKENS="1200"
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"
```

The defaults favor low latency and low cost for ordinary conversation. Change the
model or reasoning effort only after comparing representative ZoeOS tasks.

## Architecture

The active model path is:

`ChatBox -> ZoeCognitiveSession -> OpenAIResponsesTransport -> Responses API`

Local avatar commands and connected skill actions are resolved before free-form
model conversation, so those turns do not spend model tokens unnecessarily.

See `docs/architecture/COGNITIVE_CHAT.md` for the current runtime contract.

The older `zoeos_integration/chatgpt_enhanced.py` Chat Completions client is
retained only for compatibility with historical code and tests. It is not the
active Cognitive Core transport.
