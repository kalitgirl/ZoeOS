# ZoeOS Cognitive Chat Runtime v0.12

ZoeOS v0.12 connects the single primary ChatBox to a real Cognitive Core session. The visual shell no longer depends on the deterministic development reply adapter in production server startup.

## Turn pipeline

A ChatBox turn follows this runtime sequence:

`ChatBox -> ZoeVisualRuntime -> ZoeCognitiveSession -> local command / skill execution / model transport -> avatar event -> speech renderer`

The ordering is deliberate. Host-side action routing happens before free-form model conversation so a language model cannot convert an unavailable tool into an invented successful action.

### 1. Local avatar commands

Simple embodied commands such as wave, nod, point, laugh and stretch can resolve locally. They update Zoe's semantic avatar state without making an external model call.

### 2. Skill intent routing

`ZoeCognitiveSession` detects supported skill families from explicit `/skill <id>` commands and conservative intent patterns. The current router recognizes ZoeForge, Animation, ZoeVoiceGen, Live Web Research and File Understanding intents when those skill IDs are present in the discovered registry.

Detection does not equal permission to execute.

### 3. Execution binding

A skill must have a host-supplied `SkillBinding` containing a real executor plus its declared runtime permissions and optional health/payload functions.

If a skill is registered but has no ChatBox binding, Zoe reports that its executor is not connected. She does not claim the action happened.

ZoeForge is the first production ChatBox binding. It routes the canonical `zoe-nautical-v1` job into the real `ZoeForgeRunner`.

### 4. Readiness and receipts

Connected skills execute through the existing `ZoeOrchestrator.execute_skill()` path. The existing readiness checks remain authoritative:

- enabled state
- internet availability when required
- explicit permissions
- dependency readiness
- runtime health

Every attempt returns the existing execution receipt state: `blocked`, `succeeded`, or `failed`.

The model does not overwrite these outcomes.

### 5. Execution learning

v0.12 feeds ChatBox-triggered skill receipts into the v0.11 `ExecutionLearningLedger`.

The ledger remains privacy-minimized and stores execution control/outcome metadata rather than user prompts, payload contents, result summaries or full runtime error messages. Its SHA-256 hash chain remains the integrity source of truth.

Because ZoeOS uses `ThreadingHTTPServer`, v0.12 adds a process-local `RLock` around ledger verification/read/append/summarize operations so concurrent HTTP requests cannot interleave sequence/hash-chain writes.

Recurring blocker/failure signals may be included in Cognitive Core planning instructions as **advisory diagnostics only**. They cannot grant permissions, bypass readiness or health checks, or change execution receipts.

### 6. Model-backed conversation

If no local command or skill action consumes the turn, `ZoeCognitiveSession` calls its configured `CognitiveTransport`.

The default external implementation is `OpenAIResponsesTransport`. It uses the server-side Responses-compatible endpoint with Python's standard library and therefore does not require an OpenAI Python SDK dependency.

Configuration:

```bash
export OPENAI_API_KEY="..."
export ZOEOS_OPENAI_MODEL="gpt-5"                 # optional
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"  # optional
```

The API key remains server-side. It is not returned by ZoeOS health/state/chat APIs or shipped in browser assets.

If no provider key is configured, `LocalFallbackTransport` remains available. It explicitly tells the user that full model-backed conversation is not configured rather than impersonating the external Cognitive Core.

## Cognitive APIs

### `GET /api/cognitive/health`

Reports:

- active transport/provider mode
- configured model name where applicable
- discovered skill IDs
- actual ChatBox execution bindings and their health
- execution-learning ledger integrity and summary

It does not return provider secrets.

### `GET /api/cognitive/learning`

Reports the integrity state, privacy-minimized execution summary and advisory learning signals from the current ledger.

### `POST /api/chat`

Accepts:

```json
{"message":"hello Zoe"}
```

The response contains Zoe's text, semantic avatar state, active cognitive provider/model when applicable, optional skill ID, and optional real execution receipt.

## Web-search avatar rule

The pre-existing rule remains unchanged: Zoe's smartphone/search visual state may only appear around a **ready, actually started web execution**. Merely mentioning search, being offline, or failing preflight must not display a fake web-search animation.

## UI truthfulness

v0.12 removes hard-coded dashboard CPU/memory percentages and fake notification examples from the main shell. The dashboard now reads actual ZoeOS APIs to display:

- Cognitive Core provider/fallback status
- avatar renderer status
- ZoeForge readiness
- execution-ledger integrity/count
- registered vs ChatBox-connected skills
- recent in-memory conversation count

## Remaining executor work

A registered manifest is intentionally not treated as a working execution engine. As of v0.12, ZoeForge has a production ChatBox binding. ZoeVoiceGen, Zoe Animation Studio, Live Web Research and Multimodal File Understanding still require their concrete production runners to be connected before Zoe may claim those actions were performed.
