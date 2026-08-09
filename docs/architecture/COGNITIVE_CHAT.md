# ZoeOS Cognitive Chat Runtime v0.13

ZoeOS v0.12 connected the single primary ChatBox to a real Cognitive Core session. v0.13 extends the same execution architecture to ZoeVoiceGen while preserving the rule that a registered capability is not treated as executed until its concrete runtime passes readiness and returns a real receipt.

## Turn pipeline

A ChatBox turn follows:

`ChatBox -> ZoeVisualRuntime -> ZoeCognitiveSession -> local command / skill execution / model transport -> avatar event -> preferred ZoeVoiceGen speech / browser fallback`

The ordering is deliberate. Host-side action routing happens before free-form model conversation so a language model cannot convert an unavailable tool into an invented successful action.

### 1. Local avatar commands

Simple embodied commands such as wave, nod, point, laugh and stretch can resolve locally. They update Zoe's semantic avatar state without making an external model call.

### 2. Skill intent routing

`ZoeCognitiveSession` detects supported skill families from explicit `/skill <id>` commands and conservative intent patterns. The router recognizes ZoeForge, Zoe Animation Studio, ZoeVoiceGen, Live Web Research and File Understanding intents when those skill IDs are present in the discovered registry.

Detection does not equal permission to execute.

### 3. Execution binding

A skill must have a host-supplied `SkillBinding` containing a real executor plus its runtime permissions and optional health/payload functions.

If a skill is registered but has no ChatBox binding, Zoe reports that its executor is not connected. She does not claim the action happened.

Current concrete bindings:

- `forge` -> `ZoeForgeRunner`, canonical `zoe-nautical-v1` job.
- `voice` -> `ZoeVoiceGenRunner`, native TTS and validated Quick Clone TTS runtime contract when its configured backend is healthy.

For ZoeVoiceGen, voice-isolation and voice-conversion intents are recognized but intentionally fail with `voice_operation_not_connected` until those backend operations exist. Browser Quick Clone is also not exposed until a safe authorised-reference file flow exists.

### 4. Readiness and receipts

Connected skills execute through `ZoeOrchestrator.execute_skill()`. Readiness remains authoritative:

- enabled state
- internet availability when required
- explicit permissions
- dependency readiness
- runtime health.

Every attempt returns `blocked`, `succeeded`, or `failed`. The model does not overwrite those outcomes.

A configured but unhealthy ZoeVoiceGen engine is therefore blocked before execution. An unconfigured voice engine cannot produce a fabricated audio success.

### 5. Execution learning

ChatBox-triggered skill receipts feed the privacy-minimized v0.11 `ExecutionLearningLedger`.

The ledger stores control/outcome metadata rather than user prompts, payload contents, result summaries or complete runtime error strings. Its SHA-256 hash chain remains the integrity source of truth, and a process-local `RLock` prevents concurrent server requests from interleaving sequence/hash writes.

Recurring blocker/failure signals may enter Cognitive Core planning instructions as **advisory diagnostics only**. They cannot grant permissions, bypass readiness/health checks, or change receipts.

### 6. Model-backed conversation

If no local command or skill action consumes the turn, `ZoeCognitiveSession` calls its configured `CognitiveTransport`.

The default external implementation is `OpenAIResponsesTransport`. It uses the server-side Responses-compatible endpoint with Python's standard library and does not require a Python SDK dependency.

Configuration:

```bash
export OPENAI_API_KEY="..."
export ZOEOS_OPENAI_MODEL="gpt-5"                 # optional
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"  # optional
```

The provider key remains server-side and is not returned by ZoeOS health/state/chat APIs or shipped in browser assets.

If no provider key is configured, `LocalFallbackTransport` explicitly reports that full model-backed conversation is unavailable instead of impersonating it.

### 7. Speech output

After Cognitive Core produces Zoe's text, the avatar's browser speech path prefers ZoeVoiceGen native TTS through `/api/voice/tts`.

If a real ZoeVoiceGen backend returns a validated WAV, its playback drives the same utterance start/end callbacks already used for Zoe's speaking animation. If the engine is unavailable or playback fails, the UI falls back to the browser speech-synthesis engine and labels the degraded mode explicitly.

See `VOICE_RUNTIME.md` for the full backend, provenance and reference-validation contract.

## Cognitive APIs

### `GET /api/cognitive/health`

Reports:

- active model transport/provider mode
- configured model name where applicable
- discovered skill IDs
- actual ChatBox execution bindings and their health
- execution-learning integrity and summary
- current ZoeVoiceGen output health.

It does not return provider secrets.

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

The dashboard reads ZoeOS APIs rather than hard-coded demo metrics. It reports:

- Cognitive Core provider/fallback status
- ZoeVoiceGen vs browser-TTS output mode
- avatar renderer status
- ZoeForge readiness
- execution-ledger integrity/count
- registered vs ChatBox-connected skills
- recent in-memory conversation count.

## Remaining executor work

A registered manifest is intentionally not treated as a working execution engine. As of v0.13, ZoeForge and the ZoeVoiceGen TTS runtime have ChatBox bindings. Zoe Animation Studio, Live Web Research and Multimodal File Understanding still need their production execution bindings. ZoeVoiceGen VC/isolation also still needs its concrete engine operations behind the new voice runtime boundary.
