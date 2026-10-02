# Getting Started with the ZoeOS Cognitive Core

## 1. Configure the provider

Keep the API key in the ZoeOS server environment, never in browser JavaScript.

```bash
export OPENAI_API_KEY="your-key"
```

No OpenAI SDK install is required by the active transport. ZoeOS uses Python's
standard library to call the Responses API.

## 2. Choose a model profile

The default profile is intended for ordinary interactive conversation:

```bash
export ZOEOS_OPENAI_MODEL="gpt-6-luna"
export ZOEOS_OPENAI_REASONING_EFFORT="low"
export ZOEOS_OPENAI_VERBOSITY="low"
export ZOEOS_OPENAI_MAX_OUTPUT_TOKENS="1200"
```

For harder workloads, evaluate a stronger GPT-6 family model or a higher reasoning
effort against representative ZoeOS tasks before changing the release default.
Higher reasoning usually increases latency and token use.

## 3. Run ZoeOS

```bash
python run_zoeos.py
```

Open `http://127.0.0.1:8765`.

If no provider key is configured, ZoeOS launches in local fallback mode. Connected
local skills can still execute through their normal readiness and receipt gates.

## 4. How a chat turn is handled

1. ZoeOS checks local identity and avatar commands.
2. It detects connected skill requests and executes them through the host runtime.
3. Only an ordinary free-form conversation turn reaches the configured model.
4. Zoe reports successful actions only when the host supplied a real execution
   result.

This keeps simple embodied commands fast and avoids paying model tokens for work
that the deterministic runtime can handle directly.

## 5. Current configuration fields

- `ZOEOS_OPENAI_MODEL`
- `ZOEOS_OPENAI_REASONING_EFFORT`
- `ZOEOS_OPENAI_VERBOSITY`
- `ZOEOS_OPENAI_MAX_OUTPUT_TOKENS`
- `ZOEOS_OPENAI_BASE_URL`

The active implementation is `zoeos_integration/cognitive_transport.py`.

The historical `zoeos_integration/chatgpt_enhanced.py` module uses the older
Chat Completions integration and remains only for compatibility. Do not use its
temperature, max-token, or streaming environment variables as Cognitive Core
configuration.

## 6. Testing

The Cognitive Core transport and routing contract are covered by
`tests/smoke_test_v0120.py` and related runtime tests. Tests mock provider calls
and must not require paid model requests.

For the full architecture, see `docs/architecture/COGNITIVE_CHAT.md`.
