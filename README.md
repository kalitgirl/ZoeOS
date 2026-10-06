# ZoeOS

## Evolution proposals

Ask **“What should we improve next?”** in the existing ChatBox. Evolution 0.3
returns a real, local improvement proposal with evidence, required tests and a
rollback plan. **“Review your development progress”** shows its recorded history.
Open the normal owner-session launch link first, as for other skills that read
local files. No model provider is required.

Evolution reads recorded skill executions and development outcomes. A background
host synchronizer imports completed GitHub CI results for explicitly tracked
changes into the persistent Evolution Journal, retaining failures and deduplicating
reruns. Private repositories require the host's read credential; connecting the
development executor to change registration is the next step. Suggestions remain
advisory and identify when history is missing. See
[Evolution's runtime contract](docs/EVOLUTION.md).

## Zoe is an AI agent

Zoe is Kaliya's persistent AI agent, not merely a chatbot. Chat and voice are
interaction channels for goals, questions and task requests. Her role is to plan
work, use connected tools within the authorised task, and report verified results
or concrete blockers. The interface presents this as **Work with Zoe**, with a
task input rather than a canned conversation. Standalone identity questions also
receive the same agent identity without a configured language model.

This distinction does not certify general autonomy: execution still depends on
connected, healthy, authorised skill bindings. Background task execution and
scheduling must not be claimed unless implemented and verified. Existing owner
approval and execution-receipt requirements remain unchanged; an identity prompt
does not grant permissions or install missing capabilities.

## September 2026 feature integration

The current branch combines the painted-room animation candidate, canonical
image fallback, ZoeSurfaceCorrect ChatBox integration, and hardened project-state
inspection on the p8 repository baseline. See
[integration status and verification](docs/FEATURE_INTEGRATION_2026-09-17.md).
Provider weights and credentials are not bundled. A registered module is not
automatically a working backend, and the painted avatar is not a 3D model.

## Painted room integration candidate

This copy includes the v0.4.2 full-body painted room runtime. Start the existing
local shell with `python -m zoeos_ui.server`, then open
`http://127.0.0.1:8765`.

The existing stage buttons move Zoe between room-depth anchors; drag and
release her, or double-click clear stage space, to request another destination.
Chat focus, pending replies, speech and microphone listening independently hold
her attention. She brakes before turning towards you. A new requested destination
waits until the interaction ends; an interrupted old walk is not restarted.
There are no manual Pause/Resume or Move aside buttons. Hidden tabs and
back/forward page caching suspend the simulation without a time jump.
`prefers-reduced-motion` cancels travel and parks gestures. See
`docs/architecture/PAINTED_ROOM_RUNTIME_v0.4.md` for ownership and limits.

When Zoe's room position scrolls out of view, the room becomes too narrow, or you
open another workspace, the same character appears beside the workspace above
the ChatBox. Her feet settle and the room journey waits. Return to a sufficiently
visible room to continue it. Compact positioning automatically avoids supported
dialogs and panels, with no floating movement-control bar.
Speech bubbles stay within the available viewport and long text can be scrolled.

If the painted artwork fails to load or its renderer fails, Zoe's existing
canonical image/legacy rig stays in the fixed presence host above the ChatBox.
Its compact placement follows scrolling, keyboard viewport changes and workspace
switches, without claiming painted locomotion. Speech and phone cues are retained;
final page teardown releases the fallback placement listeners.

Added checks:

```bash
python tests/smoke_test_painted_room_v040.py
node --test tests/painted_room_*.test.js
python tests/http_test_painted_room.py
```

The controller tests execute the shipped app/controller with deterministic DOM
doubles and real motion/gait modules. They do not certify browser rendering or
audio hardware. Physical-iPhone visual validation remains pending. The painted
artwork is retained from the v0.4.2 candidate; existing voice backends are preserved.

The painted candidate originated from source export `a89adef` and is reconciled
with the current p8 repository baseline, including SurfaceCorrect PR #324.
It preserves ZoeCode, ChatBox audio attachments and the existing presence API.
The legacy walking guard yields to painted movement, and resizing or switching
workspaces no longer replaces a saved destination. Compact modal avoidance moves
the actual painted host and remains stable under repeated layout notifications.
`MERGE_PREPARATION_PAINTED_ROOM_v0.4.2.json` records the historical candidate;
see the September integration report above for current validation and limits.

The browser acceptance update adds wrapping stage controls and a separate
Playwright suite for desktop Chromium and phone-sized Chromium/WebKit. Its CI
workflow saves screenshots, videos and failure traces. See
[`tests/browser/README.md`](tests/browser/README.md) for scope and commands.
Manual desktop/phone-sized previews have been exercised. GitHub's real-browser
checks are required before merge; physical-device acceptance remains separate.
This update does not change the painted runtime's version or artwork.

Interrupted turns now continue from the artwork mixture already on screen.
Small heading corrections near a front/side/back boundary retain the current
view, reducing rapid view switching. The blend uses the simulation clock, so
pausing and resizing do not restart it; reduced motion selects one view directly.
This turning update is covered by automated checks, with visual review pending.

ZoeOS is one application with one primary ChatBox and one persistent Zoe avatar. Zoe's Cognitive Core owns conversation, routes requests into ready ZoeOS skills, preserves execution truth through receipts, and keeps the same Zoe visible while the workspace changes.

v0.14 integrates the canonical **ZoeVoiceGen v1.2** runtime on top of the existing **Cognitive Planner component v0.13.0**. Zoe now prefers real ZoeVoiceGen audio for her spoken replies when a configured backend is healthy, while browser TTS remains an explicit fallback rather than being mislabeled as ZoeVoiceGen. The planner's verified-learning ranking remains advisory and non-executable.

## ZoeSurfaceCorrect integration

The main ChatBox now connects to **ZoeSurfaceCorrect 0.1.1**, an experimental
tattoo verification and correction skill built on ImageGen v1.0.3. Use
`/skill surfacecorrect help` after opening the owner-session launch link.
It supports preview plans, saved similarity reports, and locally generated
corrections with final verification and protected pixels outside target regions.
See [the request format and runtime requirements](skills/surfacecorrect/README.md).
Local model weights are required for correction; no real-model quality claim
is made by this integration.

## v0.10 Cognitive skill execution

ZoeOS v0.10 adds preflighted skill execution with readiness checks, execution receipts, avatar-aware lifecycle events, and auditable runtime behavior while retaining the single-app, single-ChatBox architecture.

## Neon Dashboard + Character UI

The canonical avatar image decoding and startup fallback repair is documented in
[AVATAR_IMAGE_REPAIR.md](AVATAR_IMAGE_REPAIR.md). It also removes duplicate page
scripts/IDs and corrects hidden-workspace and chat-bar layout. The separate
painted-room walking candidate is now integrated separately; final animation
quality and voice likeness must not be inferred from the image repair.

The `feature/neon-dashboard-character-ui` integration brings the approved dark neon purple/pink dashboard direction into the executable local shell. The dashboard now exposes calendar, task, system status, music, notes, mood, wardrobe, chat preview, quick-action and persistent-character surfaces while keeping the canonical Zoe avatar mounted in the main UI.

The runtime remains identity-locked to the canonical Zoe character package under `character/`. Styling, mood and wardrobe UI can change without replacing Zoe's core identity. The approved dashboard concept is recorded in `docs/design/NEON_DASHBOARD_V1.md`.

## v0.8 Skill Extensibility
## Native macOS / Xcode

ZoeOS now includes a native SwiftUI development shell. Open:

```text
macOS/ZoeOS/ZoeOS.xcodeproj
```

The Xcode target launches the same local `run_zoeos.py` backend and embeds the existing ZoeOS interface in a native `WKWebView`, so the Xcode app does not fork or fake a second Cognitive Core. See `macOS/ZoeOS/README.md`.

## Run ZoeOS

The primary ChatBox supports [file, image and video attachments](docs/CHAT_MEDIA.md)
through its paperclip, drag-and-drop and image paste. Zoe Animation Studio also
has a [configurable ComfyUI Wan2.2 LightX2V executor](docs/WAN_RUNTIME.md), with
validated video artifacts and real execution receipts when its backend is ready.
Install or repair the video backend from **Settings → Video generation**;
ZoeOS manages its local installation, background setup and automatic startup.

Requires Python 3.10+ for the local shell.

```bash
python run_zoeos.py
```

Then open:

```text
http://127.0.0.1:8765
```

Without external providers, ZoeOS still launches truthfully. The Cognitive Core reports local fallback mode and the voice panel reports browser TTS fallback. Zoe does not invent model responses, skill executions, generated audio, or learned actions.

## Cognitive Core conversation

Set the model provider key in the **server environment**, never browser JavaScript:

```bash
export OPENAI_API_KEY="your-key"
python run_zoeos.py
```

Optional configuration:

```bash
export ZOEOS_OPENAI_MODEL="gpt-6-luna"
export ZOEOS_OPENAI_REASONING_EFFORT="low"
export ZOEOS_OPENAI_VERBOSITY="low"
export ZOEOS_OPENAI_MAX_OUTPUT_TOKENS="1200"
export ZOEOS_OPENAI_BASE_URL="https://api.openai.com/v1"
```

The defaults target low-latency everyday conversation. Raise reasoning effort or
choose a stronger GPT-6 family model only when representative evaluations show a
quality gain worth the additional latency and cost. The active Cognitive Core
uses the Responses API transport in `zoeos_integration/cognitive_transport.py`;
the older `chatgpt_enhanced.py` module is retained for compatibility only.

To opt into GPT-6 Astra for demanding reasoning or coding, set the model in the
ZoeOS server's environment and restart the server:

```bash
export ZOEOS_OPENAI_MODEL="gpt-6-astra"
python run_zoeos.py
```

Keep provider keys in private server configuration, never in tracked docs or
browser code. The default profile remains GPT-6 Luna with low reasoning effort.

`POST /api/chat` routes local embodied commands, connected skill requests, and normal model conversation through `ZoeCognitiveSession`. Connected skills execute through readiness gates and real execution receipts. Registered skills without a working ChatBox executor are reported as unavailable rather than simulated.

## Cognitive Planner component v0.13

The current mainline planner ranks bounded next-step proposals using control-plane state, deterministic release failures, verified execution-learning signals, and the static safe backlog in that priority order.

Learning-derived proposals are advisory only and remain `executable: false`. Corrupt execution-learning data is ignored for ranking, and learning cannot bypass permissions, readiness, change-plan validation, tests, or release promotion.

See `LEARNING_PLANNER_POLICY.json` and `zoeos_integration/next_step_planner.py`.

## ZoeVoiceGen v1.2

ZoeVoiceGen remains the single canonical Zoe voice-generation project. Its design is VC-first, with voice isolation as a core preprocessing stage and target-speaker/singer extraction as the planned extension for rejecting chatter or backing vocals.

v0.14 adds the executable ZoeOS runtime bridge in `skills/voicegen/runner.py` and preserves the two canonical TTS modes:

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

The command must write a valid WAV file to the requested output path and return exit code `0`. It may print JSON containing `engine`, `model`, and `synthetic_marking_applied`.

### Voice options

```bash
export ZOEVOICEGEN_VOICE_ID="zoe"
export ZOEVOICEGEN_TTS_MODE="native_tts"
export ZOEVOICEGEN_SYNTHETIC_MARKING="1"   # optional
```

### Quick Clone reference rules

The current direct reference validator accepts preprocessed WAV references and enforces:

- an authorised reference supplied explicitly by the calling workflow
- 1 to 30 seconds duration
- at least 16 kHz sample rate
- mono or stereo
- bounded file size
- valid WAV structure.

Other audio formats are intentionally not silently accepted by this bridge. They should first pass through ZoeVoiceGen's voice-isolation/preprocessing path once that production backend operation is connected.

The browser `/api/voice/tts` endpoint is deliberately `native_tts` only in v0.14. Quick Clone is not exposed through a browser path that lacks a proper authorised file-reference/upload flow.

## Automatic Zoe avatar speech

The browser loads `voice-output.js` before the main avatar application code. It wraps the existing speech-output path so Zoe's current speaking animation continues to receive start/end events unchanged.

When ZoeVoiceGen is healthy:

1. Zoe's reply is submitted to `/api/voice/tts` in `native_tts` mode.
2. ZoeOS validates the returned WAV before reporting success.
3. The browser plays `/api/voice/audio?artifact_id=...`.
4. `speak_started` / `speak_finished` continue to drive body and mouth motion.
5. The UI reports ZoeVoiceGen as the current voice source.

When ZoeVoiceGen is unhealthy or synthesis/playback fails, Zoe falls back to the browser speech-synthesis engine and visibly reports **Browser TTS fallback**.

For iPhone/iPad browsers, the voice layer primes one reusable audio channel on the first genuine pointer, touch, or keyboard interaction. Generated WAV audio then reuses that authorised channel, reducing autoplay-policy failures after asynchronous synthesis.

## Voice provenance and privacy

Successful ZoeVoiceGen outputs create a provenance sidecar containing project/version, mode, voice ID, backend/engine/model, text hash and character count, optional reference hash/duration, synthetic-marking state, and validated audio metadata.

Raw spoken text is not copied into provenance. Temporary command-backend request JSON necessarily contains the raw text while the engine is running, but v0.14 deletes that file in a `finally` path after **both successful and failed** attempts. Partial audio from a failing backend is removed as well.

## Voice runtime APIs

```text
GET  /api/voice/health
POST /api/voice/tts
GET  /api/voice/audio?artifact_id=<id>
GET  /api/voice/provenance?artifact_id=<id>
```

`/api/cognitive/health` also reports the current `voice` skill binding and voice-output backend state.

## Execution truth and learning

v0.10 introduced auditable skill execution receipts. v0.11 added the privacy-minimized SHA-256 hash-chained execution-learning ledger. v0.12 connected ChatBox-triggered skill executions to that ledger. The planner component v0.13 can rank verified recurring signals without making them executable, and v0.14 includes ZoeVoiceGen skill attempts in the same readiness/receipt/learning path.

## Zoe's persistent avatar

The identity-preserving WebGL 2.5D rig remains the active visual runtime. It deforms Zoe's approved canonical texture instead of generating a replacement character.

Zoe remains visible across Home, Projects, Creations, Memory, Tools and Settings and supports breathing, posture drift, safe-anchor walking, drag/snap relocation, speaking motion, gestures, and autonomous fidgets. WebGL failure falls back to the canonical static image and reduced-motion preferences are respected.

The smartphone/search state remains restricted to genuine ready, started web execution. Merely mentioning web search, being offline, or failing preflight cannot trigger a fake phone-search animation.

## ZoeForge

ZoeForge v1.1 remains connected to the ChatBox through the same readiness/receipt lifecycle. Its canonical `zoe-nautical-v1` job can use Hunyuan3D-2mv when the configured GPU backend is ready. ZoeOS never renames a GLB and calls it a successful USDZ conversion.

### Working runtime principles

- One primary ChatBox across the application.
- Zoe remains visibly present across ZoeOS workspaces.
- Canonical Zoe texture preserved through WebGL mesh deformation rather than character regeneration.
- Safe-anchor relocation with animated walking cadence and drag/snap positioning.
- Autonomous nonverbal fidgets while Zoe is idle.
- Browser text-to-speech with visible speaking and mouth-motion hooks.
- Optional browser speech recognition when available.
- Real-web-only smartphone state preserved. Fake searching-phone animation remains forbidden.
- Static avatar fallback when WebGL is unavailable and reduced-motion handling when requested by the OS/browser.
- Renderer-neutral `ZoeVisualRuntime` and semantic avatar controller remain compatible with a future Live2D, Spine, Rive or 3D renderer.
- v0.8 automatic skill discovery and manifest validation remain intact.
## Current production boundary

v0.14 creates the **runtime connection** for ZoeVoiceGen and makes it the preferred avatar speech path, but it does not pretend the underlying trained Zoe voice model already exists inside this repository. A real `ZOEVOICEGEN_URL` service or `ZOEVOICEGEN_COMMAND` engine must be configured before ZoeVoiceGen audio is reported as ready.

Still to be connected or deepened:

- native trainable Zoe TTS/VC model implementation behind the new ZoeVoiceGen runtime contract
- voice-isolation and voice-conversion backend operations through the ChatBox
- safe authorised-reference upload/file selection for browser Quick Clone
- additional Zoe Animation Studio backends beyond the connected Wan2.2/ComfyUI runtime
- Live Web Research and Multimodal File Understanding production executors
- richer phoneme/viseme timing for the avatar
- a higher-detail artist-authored Live2D/Spine/Rive/3D character rig if authored assets later replace the current canonical mesh texture.

The current rig is a working 2.5D deformation system, not an artist-authored Live2D/Spine skeletal model. It creates independent approximate motion around major body regions, but the single canonical texture limits true hand articulation, independent eye/blink artwork, detailed mouth shapes, occlusion-aware limb layering and physical hair/cloth simulation. Those can be upgraded later without replacing ZoeOS's state, skill, ChatBox or character-identity architecture.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/AVATAR_RUNTIME.md`, `character/ZoeOS_Character_Manifest_v1.0.json`, `tests/smoke_test_v082_mesh_rig.py`, and `releases/v0.10.0/CHANGELOG.txt`.
None of those remaining engines are presented as already complete.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/COGNITIVE_CHAT.md`, `docs/architecture/VOICE_RUNTIME.md`, `docs/architecture/EXECUTION_LEARNING.md`, `docs/architecture/AVATAR_RUNTIME.md`, `LEARNING_PLANNER_POLICY.json`, and `tests/smoke_test_v0140_voice.py`.
