# ZoeOS v0.12.0

ZoeOS is one application with one primary ChatBox and one persistent Zoe avatar. Zoe's Cognitive Core owns conversation, routes requests into ready ZoeOS skills, preserves execution truth through receipts, and keeps the same Zoe visible while the workspace changes.

Current registered skill families include Zoe Animation Studio, ZoeVoiceGen, ZoeForge, Live Web Research, and Multimodal File Understanding. Registration does **not** imply a skill is executable from the ChatBox: v0.12 reports that distinction explicitly and never invents a successful action.

## Run ZoeOS

Requires Python 3.10+ for the local shell.

```bash
python run_zoeos.py
```

Then open:

```text
http://127.0.0.1:8765
```

Without an external model provider, Zoe starts in a truthful local fallback mode. Her avatar, local commands, runtime health and connected skills remain available, but she tells you that the full conversational model is not configured.

## Enable model-backed Cognitive Core conversation

Set the API key in the **server environment**, never in browser JavaScript:

```bash
export OPENAI_API_KEY="your-key"
python run_zoeos.py
```

Optional configuration:

```bash
export ZOEOS_OPENAI_MODEL="gpt-5"
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"
```

ZoeOS uses the Responses-compatible `/responses` endpoint directly through Python's standard library, so the local shell does not require the OpenAI Python SDK. The API key is not returned by `/api/state`, `/api/cognitive/health`, chat responses, or browser assets.

## v0.12 Cognitive Core ChatBox

`POST /api/chat` is now attached to `ZoeCognitiveSession` rather than the old deterministic development responder.

Each ChatBox turn follows this order:

1. Detect an explicit local avatar command such as wave, nod or point when appropriate.
2. Detect requests that match registered ZoeOS skill families.
3. For a connected skill, run readiness/permission/health checks and execute it through the existing receipt lifecycle.
4. If a registered skill has no ChatBox executor yet, say so instead of pretending it ran.
5. For normal conversation, call the configured Cognitive Core model transport.
6. Drive Zoe's visible gesture/emotion state from the resulting turn.

ZoeForge v1.1 is currently connected to the ChatBox execution path. Requests to generate Zoe's canonical 3D model route into the real ZoeForge runner and return the real execution receipt. Other registered skills remain visible in the capability map and will be connected as their production runners land.

Useful runtime endpoints:

```text
GET  /api/health
GET  /api/state
GET  /api/avatar/capabilities
GET  /api/cognitive/health
GET  /api/cognitive/learning
POST /api/chat
POST /api/avatar/event
POST /api/zoeforge/generate
GET  /api/zoeforge/status
GET  /api/zoeforge/artifact
```

## Execution truth and learning

v0.10 introduced auditable skill execution receipts. v0.11 added the privacy-minimized, SHA-256 hash-chained execution-learning ledger. v0.12 connects ChatBox-triggered skill executions to that same ledger.

The ledger stores control/outcome metadata such as skill ID, execution status, blockers, warnings and error class. It deliberately does not store the user prompt, execution payload, result-summary contents or full runtime error text.

The threaded ZoeOS server now serializes ledger reads/appends with a process-local re-entrant lock so concurrent requests cannot interleave hash-chain sequence writes. Learning signals are advisory only and can never grant permissions, bypass health/readiness checks or rewrite execution truth.

## Zoe's persistent avatar

The v0.8.2 identity-preserving WebGL 2.5D rig remains the active visual runtime. It deforms Zoe's approved canonical texture instead of generating a replacement character.

Zoe remains visible across Home, Projects, Creations, Memory, Tools and Settings and supports:

- breathing and subtle posture movement
- alternating walking cadence between safe UI anchors
- drag/snap relocation
- speaking/body-motion hooks
- wave, point, nod, thinking, celebration, playful/flirty acting, laugh, comfort and listening
- autonomous fidgets including hair play, sleeve/hat/pendant adjustments, nail checks, weight shifts, boot taps, sighs and look-around behavior
- browser text-to-speech and optional browser speech recognition
- static fallback if WebGL cannot initialize
- reduced-motion preferences

The smartphone/search state remains restricted to genuine ready, started web execution. Offline or blocked requests cannot trigger a fake search animation.

## ZoeForge

ZoeForge v1.1 uses the canonical `zoe-nautical-v1` multiview job and a real Hunyuan3D-2mv backend when configured. It can run against a local CUDA installation or a private GPU worker. It never renames a GLB to pretend a USDZ conversion succeeded.

See `skills/zoeforge/README.md` for GPU configuration.

## Skill extensibility

Skills are discovered from validated manifests under `skills/`. Adding a valid skill does not require editing the central registry. Every skill declares its inputs, outputs, permissions, dependencies, internet requirement, status and tests.

A discovered skill still has to pass runtime readiness and have a real execution binding before Cognitive Core may claim it performed an action.

See `SKILL_MANIFEST_SCHEMA.json` and `skills/README.md`.

## Current production boundary

v0.12 removes the biggest ChatBox placeholder: normal conversation can now use a real model provider, and connected skills can execute from the same ChatBox with real receipts.

Still to be connected as production runners are available:

- ZoeVoiceGen as the primary speech/audio engine instead of browser TTS
- Zoe Animation Studio's production renderer from ChatBox execution
- live-web and multimodal-file executors behind their registered skill manifests
- a higher-detail artist-authored Live2D/Spine/Rive/3D character rig if/when those authored assets replace the current canonical mesh texture

None of those missing runners are presented as already working.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/COGNITIVE_CHAT.md`, `docs/architecture/EXECUTION_LEARNING.md`, `docs/architecture/AVATAR_RUNTIME.md`, and `tests/smoke_test_v0120.py`.
