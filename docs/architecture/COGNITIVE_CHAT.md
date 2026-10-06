# ZoeOS Cognitive Chat Runtime v0.14

ZoeOS v0.12 connected the single primary ChatBox to a real Cognitive Core session. The Cognitive Planner component v0.13 added advisory next-step ranking from verified execution learning. ZoeOS v0.14 extends the same execution architecture to ZoeVoiceGen while preserving both constraints: a registered capability is not treated as executed until its concrete runtime passes readiness and returns a real receipt, and learned planner proposals remain non-executable.

## Turn pipeline

A ChatBox turn follows:

`ChatBox -> ZoeVisualRuntime -> ZoeCognitiveSession -> local command / skill execution / model transport -> avatar event -> preferred ZoeVoiceGen speech / browser fallback`

Host-side action routing happens before free-form model conversation so a language model cannot convert an unavailable tool into an invented successful action.

### Creator identity and user instructions

`zoeos_integration/identity.py` defines Kaliya Hughes (Kali) as the creator of Zoe
and ZoeOS. `ZoeCognitiveSession.instructions()` includes this application identity
and directions to follow her explicit requests, corrections and preferences on
every model turn. It does not depend on retained chat history or a provider's
default persona. Old assistant claims naming another creator are identified as
errors; the conversation itself is preserved.

Standalone creator questions (including “Did Apple create you?”) and direct
vendor-creator claims resolve locally with `provider: local_identity`, even
without a configured model. Longer requests, quotations and questions about the
underlying model or speech provider still reach normal routing. Component
provenance remains truthful: Kaliya's authorship of ZoeOS is separate from the
development of any third-party model, operating system or speech engine.

The successful model-response path also corrects explicit first-person or
application authorship clauses such as “as an AI chatbot developed by Apple”
before the reply reaches the shared display, speech and conversation-history
path. This narrow factual repair preserves the rest of the reply, including
refusals and capability limits, and does not replace Apple mentions in component
descriptions, negated claims, code or quotations. Response metadata records
`identity_attribution_corrected`; actual model/provider metadata is preserved.
This covers tested claim forms rather than guaranteeing arbitrary model wording.

Only user/assistant dialogue is forwarded from conversation history; trusted
instructions use the separate host instruction field. Creator identity does not
grant runtime permissions or change skill readiness checks.

### 1. Local avatar commands

Simple embodied commands such as wave, nod, point, laugh and stretch can resolve locally without an external model call.

Commands must consume the whole message, allowing a Zoe salutation and polite
phrasing. Requests such as “Think through this bug”, “Point out the mistakes” or
“Do not wave at me” go to conversation rather than receiving an animation-only
acknowledgement.

### 2. Skill intent routing

`ZoeCognitiveSession` detects supported skill families from explicit `/skill <id>` commands and conservative intent patterns. The router recognizes ZoeForge, Zoe Animation Studio, ZoeVoiceGen, Live Web Research and File Understanding when those IDs exist in the discovered registry.

Detection does not equal permission to execute.

### 3. Execution binding

A skill must have a host-supplied `SkillBinding` containing a real executor plus runtime permissions and optional health/payload functions.

If a skill is registered but has no ChatBox binding, Zoe reports that its executor is not connected. She does not claim the action happened.

Current concrete bindings:

- `forge` -> `ZoeForgeRunner`, canonical `zoe-nautical-v1` job.
- `voice` -> `ZoeVoiceGenRunner`, native TTS and validated Quick Clone TTS runtime contract when its configured backend is healthy.

For ZoeVoiceGen, voice-isolation and voice-conversion intents are recognized but intentionally fail with `voice_operation_not_connected` until those backend operations exist. Browser Quick Clone is not exposed until a safe authorised-reference file flow exists.

### 4. Readiness and receipts

Connected skills execute through `ZoeOrchestrator.execute_skill()`. Readiness remains authoritative:

- enabled state
- internet availability when required
- explicit permissions
- dependency readiness
- runtime health.

Every attempt returns `blocked`, `succeeded`, or `failed`. The model does not overwrite those outcomes.

A configured but unhealthy ZoeVoiceGen engine is therefore blocked before execution. An unconfigured voice engine cannot produce a fabricated audio success.

### 5. Execution learning and planner

ChatBox-triggered skill receipts feed the privacy-minimized v0.11 `ExecutionLearningLedger`.

The Cognitive Planner component v0.13 may rank verified recurring blocker/failure signals as advisory next-step proposals. Control-plane repair and deterministic release-validation failures still outrank learned proposals, corrupt learning data is ignored, and learned proposals remain `executable: false`.

Learning cannot grant permissions, bypass readiness/health checks, or change receipts.

### 6. Model-backed conversation

If no local command or skill action consumes the turn, `ZoeCognitiveSession` calls its configured `CognitiveTransport`.

The default external implementation is `OpenAIResponsesTransport`, using the server-side Responses-compatible endpoint with Python's standard library.

Configuration:

```bash
export OPENAI_API_KEY="your-key"
export ZOEOS_OPENAI_MODEL="gpt-6-luna"                    # optional
export ZOEOS_OPENAI_REASONING_EFFORT="low"                # optional
export ZOEOS_OPENAI_VERBOSITY="low"                       # optional
export ZOEOS_OPENAI_MAX_OUTPUT_TOKENS="1200"              # optional
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"  # optional
```

The default profile is deliberately latency- and cost-conscious for ordinary
conversation. ZoeOS exposes reasoning effort, verbosity, and output-token limits
at the active Responses request boundary so harder deployments can opt into more
reasoning without reintroducing temperature-based sampling. Model or reasoning
changes should be evaluated on representative ZoeOS turns before becoming release
defaults.

To opt into GPT-6 Astra for demanding reasoning or coding, set the model in the
ZoeOS server's environment and restart the server:

```bash
export ZOEOS_OPENAI_MODEL="gpt-6-astra"
python run_zoeos.py
```

Edit these settings in the server's shell or private environment configuration.
Keep provider keys out of tracked docs and browser code. The default profile
remains GPT-6 Luna with low reasoning effort.

#### Prompt caching and request metrics

For GPT-5.6 and later models, the transport requests implicit prompt caching with
a 30-minute minimum TTL. The model-facing prompt is ordered as:

1. stable Zoe identity, execution, privacy, style, and example instructions;
2. changing runtime capability and learning context;
3. preserved conversation history and the current user turn.

`ZoeCognitiveSession` keeps the stable sections before the structured
`# Runtime context` suffix inside the trusted top-level `instructions` field.
Conversation history remains append-only in `input`, and provider input therefore
stays dialogue-only rather than mixing trusted host instructions into chat history.

Every provider response retains the raw usage object and also records normalized
per-turn metrics for input tokens, cached input tokens, cache-write tokens, output
tokens, reasoning tokens, total tokens, and end-to-end provider latency in
milliseconds. Missing provider fields remain null rather than being guessed.

Prompt caching is an optimization to measure, not a guaranteed saving on each
request. GPT-5.6-and-later cache writes and cache reads can have different billing
multipliers, and a reusable prefix must meet the provider's minimum cacheable
length before cached-token reuse can appear. ZoeOS therefore reports actual cache
usage instead of claiming a cache hit from configuration alone.

### Model comparison harness

`benchmarks/cognitive_eval/` contains a deterministic comparison harness for the
model-backed conversation path. The current development profiles are
`gpt-6-luna` with low reasoning and `gpt-6.1-sol` with medium reasoning.

The suite records selected ZoeOS conversation invariants using host-side checks,
not a second judge model. Scored reports include pass rate, mean rubric score,
p50/p95 provider latency, input/cache-write/cache-read/output/reasoning tokens,
realized cache-hit ratio, total token cost, and cost per passing case. The
comparison artifact deliberately does not select a winner.

All validation and scoring commands are offline by default. A live evaluation is
fail-closed unless `--confirm-paid`, `ZOEOS_ALLOW_PAID_MODEL_EVAL=1`, and a
provider key are all present. Normal CI must not enable that gate. Pricing in the
profile file is dated evaluation input and must be revalidated before a later
paid run.

The provider key remains server-side and is not returned by ZoeOS health/state/chat APIs or shipped in browser assets.

If no provider key is configured, `LocalFallbackTransport` explicitly reports that full model-backed conversation is unavailable instead of impersonating it.

### 7. Speech output

After Cognitive Core produces Zoe's text, the avatar speech path prefers ZoeVoiceGen native TTS through `/api/voice/tts`.

If a real ZoeVoiceGen backend returns a validated WAV, its playback drives the same utterance start/end callbacks used for Zoe's speaking animation. If the engine is unavailable or playback fails, the UI falls back to browser speech synthesis and labels the degraded mode explicitly.

See `VOICE_RUNTIME.md` for the backend, provenance and reference-validation contract.

## Cognitive APIs

### `GET /api/cognitive/health`

Reports the active model transport, discovered skills, actual ChatBox execution bindings, execution-learning integrity/summary, and current ZoeVoiceGen output health. It does not return provider secrets.

### `GET /api/cognitive/learning`

Reports the integrity state, privacy-minimized execution summary and advisory learning signals.

### `POST /api/chat`

Accepts:

```json
{"message":"hello Zoe"}
```

The response contains Zoe's text, semantic avatar state, active cognitive provider/model when applicable, optional skill ID, and optional real execution receipt.

## Web-search avatar rule

Zoe's smartphone/search visual state may only appear around a **ready, actually started web execution**. Merely mentioning search, being offline, or failing preflight must not display a fake web-search animation.

## UI truthfulness

The dashboard reads ZoeOS APIs rather than hard-coded demo metrics. It reports Cognitive provider/fallback status, ZoeVoiceGen vs browser-TTS output mode, avatar renderer state, ZoeForge readiness, execution-ledger integrity/count, registered vs connected skills, and recent in-memory conversation count.

## Remaining executor work

As of ZoeOS v0.14, ZoeForge and the ZoeVoiceGen TTS runtime have ChatBox bindings. Zoe Animation Studio, Live Web Research and Multimodal File Understanding still need production execution bindings. ZoeVoiceGen VC/isolation also still needs concrete engine operations behind the voice runtime boundary.
