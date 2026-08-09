# ZoeOS v0.13.0

ZoeOS is one application with one primary ChatBox and one persistent Zoe avatar. Zoe's Cognitive Core owns conversation, routes requests into ready ZoeOS skills, preserves execution truth through receipts, and keeps the same Zoe visible while the workspace changes.

v0.13 connects the canonical **ZoeVoiceGen v1.2** runtime into that same application. Zoe now prefers real ZoeVoiceGen audio for her spoken replies when a configured backend is healthy, while browser TTS remains an explicit fallback rather than being mislabeled as ZoeVoiceGen.

## Run ZoeOS

Requires Python 3.10+ for the local shell.

```bash
python run_zoeos.py
```

Then open:

```text
http://127.0.0.1:8765
```

Without external providers, ZoeOS still launches truthfully. The Cognitive Core reports local fallback mode and the voice panel reports browser TTS fallback. Zoe does not invent model responses, skill executions, or generated audio.

## Cognitive Core conversation

Set the model provider key in the **server environment**, never browser JavaScript:

```bash
export OPENAI_API_KEY="your-key"
python run_zoeos.py
```

Optional configuration:

```bash
export ZOEOS_OPENAI_MODEL="gpt-5"
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"
```

`POST /api/chat` routes local embodied commands, connected skill requests, and normal model conversation through `ZoeCognitiveSession`. Connected skills execute through readiness gates and real execution receipts. Registered skills without a working ChatBox executor are reported as unavailable rather than being simulated.

## ZoeVoiceGen v1.2

ZoeVoiceGen remains the single canonical Zoe voice-generation project. Its design is VC-first, with voice isolation as a core preprocessing stage and target-speaker/singer extraction as the planned extension for rejecting chatter or backing vocals.

v0.13 adds the executable ZoeOS runtime bridge in `skills/voicegen/runner.py` and preserves the two canonical TTS modes:

- `native_tts`: the preferred mode for Zoe's own avatar speech.
- `quick_clone_tts`: optional short-reference TTS for an authorised reference clip, with reference validation before execution.

The bridge supports two private/local backend contracts and never fabricates audio when neither is available.

### Option A: private/local HTTP backend

```bash
export ZOEVOICEGEN_URL="http://127.0.0.1:8788"
export ZOEVOICEGEN_TOKEN="optional-private-token"
python run_zoeos.py
```

Expected backend contract:

```text
GET  /health
POST /tts
```

`GET /health` returns JSON describing readiness, engine/version and supported modes. `POST /tts` accepts the ZoeVoiceGen request JSON and may return either WAV audio directly or JSON containing `audio_base64` plus optional engine/model/marking metadata.

### Option B: local ZoeVoiceGen command

```bash
export ZOEVOICEGEN_COMMAND="python /path/to/zoevoicegen_backend.py"
python run_zoeos.py
```

ZoeOS invokes the configured command without `shell=True` and appends:

```text
--request <temporary-request.json> --output <target.wav>
```

The command must write a valid WAV file to the requested output path and return exit code `0`. It may print a JSON object containing `engine`, `model`, and `synthetic_marking_applied`.

### Voice options

```bash
export ZOEVOICEGEN_VOICE_ID="zoe"
export ZOEVOICEGEN_TTS_MODE="native_tts"
export ZOEVOICEGEN_SYNTHETIC_MARKING="1"   # optional
```

### Quick Clone reference rules

The current direct reference validator accepts preprocessed WAV references and enforces:

- authorised reference supplied explicitly by the calling workflow
- 1 to 30 seconds duration
- at least 16 kHz sample rate
- mono or stereo
- bounded file size
- valid WAV structure

Other audio formats are intentionally not silently accepted by this bridge. They should first pass through ZoeVoiceGen's voice-isolation/preprocessing path once that production backend operation is connected.

The browser `/api/voice/tts` endpoint is deliberately `native_tts` only in v0.13. Quick Clone is not exposed through an unsafe browser path that lacks a proper authorised file-reference/upload flow.

## Automatic Zoe avatar speech

The browser loads `voice-output.js` before the main avatar application code. It wraps the existing speech output path so the rest of Zoe's speaking animation continues to receive start/end events unchanged.

When ZoeVoiceGen is healthy:

1. Zoe's text reply is submitted to `/api/voice/tts` in `native_tts` mode.
2. ZoeOS validates the returned WAV before announcing success.
3. The browser plays `/api/voice/audio?artifact_id=...`.
4. Zoe's semantic `speak_started` / `speak_finished` events continue to drive body and mouth motion.
5. The UI reports ZoeVoiceGen as the current voice source.

When ZoeVoiceGen is not healthy or synthesis/playback fails, the wrapper falls back to the original browser speech synthesis and visibly reports **Browser TTS fallback**.

For iPhone/iPad browsers, the voice layer primes one reusable audio channel on the first real pointer/touch/keyboard interaction. This reduces autoplay-policy failures when generated speech arrives after an asynchronous backend request.

## Voice provenance and privacy

Successful ZoeVoiceGen outputs create a provenance sidecar containing:

- ZoeVoiceGen project/version
- operation and TTS mode
- voice ID
- backend, engine and model identifiers
- SHA-256 hash of the spoken text, not the text itself
- text character count
- validated reference hash/duration when Quick Clone is used
- output audio hash, size, duration, sample rate and channel count
- whether synthetic marking was requested and whether the backend reports applying it

Temporary backend request JSON necessarily contains the raw TTS text while the engine is running. v0.13 deletes that request file in a `finally` path after **both successful and failed** attempts. Partial audio produced by a failing backend is also removed.

## Voice runtime APIs

```text
GET  /api/voice/health
POST /api/voice/tts
GET  /api/voice/audio?artifact_id=<id>
GET  /api/voice/provenance?artifact_id=<id>
```

`/api/cognitive/health` also reports the current `voice` skill binding and voice-output backend state.

## Execution truth and learning

v0.10 introduced auditable skill execution receipts. v0.11 added the privacy-minimized SHA-256 hash-chained execution-learning ledger. v0.12 connected ChatBox-triggered skill executions to that ledger, and v0.13 now includes ZoeVoiceGen skill attempts in the same readiness/receipt path.

The ledger stores execution control/outcome metadata rather than prompts, payload contents, result summaries or complete runtime errors. Learning signals remain advisory only and cannot grant permissions, bypass readiness, or rewrite execution outcomes.

## Zoe's persistent avatar

The identity-preserving WebGL 2.5D rig remains the active visual runtime. It deforms Zoe's approved canonical texture instead of generating a replacement character.

Zoe remains visible across Home, Projects, Creations, Memory, Tools and Settings and supports breathing, posture drift, safe-anchor walking, drag/snap relocation, speaking motion, gestures, and autonomous fidgets. WebGL failure falls back to the canonical static image and reduced-motion preferences are respected.

The smartphone/search state remains restricted to genuine ready, started web execution. Merely mentioning web search, being offline, or failing preflight cannot trigger a fake phone-search animation.

## ZoeForge

ZoeForge v1.1 remains connected to the ChatBox through the same readiness/receipt lifecycle. Its canonical `zoe-nautical-v1` job can use Hunyuan3D-2mv when the configured GPU backend is ready. ZoeOS never renames a GLB and calls it a successful USDZ conversion.

## Skill extensibility

Skills are discovered from validated manifests under `skills/`. Discovery does not imply runtime readiness. A skill must still pass permissions, dependency, internet and health checks and have a real execution binding before Zoe may say that it performed an action.

## Current production boundary

v0.13 creates the **runtime connection** for ZoeVoiceGen and makes it the preferred avatar speech path, but it does not pretend the underlying trained Zoe voice model already exists inside this repository. A real `ZOEVOICEGEN_URL` service or `ZOEVOICEGEN_COMMAND` engine must be configured before ZoeVoiceGen audio is reported as ready.

Still to be connected or deepened:

- the native trainable Zoe TTS/VC model implementation behind the new ZoeVoiceGen runtime contract
- voice-isolation and voice-conversion backend operations through the ChatBox
- safe authorised-reference upload/file selection for browser Quick Clone
- Zoe Animation Studio production execution from the ChatBox
- Live Web Research and Multimodal File Understanding production executors
- a higher-detail artist-authored Live2D/Spine/Rive/3D character rig if authored assets later replace the current canonical mesh texture

None of those remaining engines are presented as already complete.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/COGNITIVE_CHAT.md`, `docs/architecture/VOICE_RUNTIME.md`, `docs/architecture/EXECUTION_LEARNING.md`, `docs/architecture/AVATAR_RUNTIME.md`, and `tests/smoke_test_v0130_voice.py`.
