# ZoeOS v0.8.0

ZoeOS is one application with one primary ChatBox and one persistent Zoe interface. Cognitive Core is the shared brain and selects/chains skills automatically rather than requiring the user to open separate feature apps.

v0.8 adds the first working visual shell and persistent animated Zoe runtime. Zoe can walk between safe UI anchors, speak through a local browser-TTS adapter, react with gestures and emotion states, remain visible as the workspace changes, and expose a stable renderer-neutral state contract for a later Live2D/Spine/Rive/3D rig.

The canonical Zoe v1.0 character master and manifest are stored under `character/`, and the current browser renderer uses the approved Zoe reference art rather than inventing a replacement character.

## Run the working visual shell

Requires Python 3.10+ and no third-party packages.

```bash
python run_zoeos.py
```

Then open:

```text
http://127.0.0.1:8765
```

The bottom ChatBox is the primary interaction surface. Try messages such as `hello Zoe, wave`, `think about this`, `celebrate`, `move left`, or `move right` to exercise the development conversation/animation loop.

## What is working in v0.8

- One primary ChatBox.
- Persistent canonical Zoe UI presence.
- Safe-anchor walking and drag/snap positioning.
- Idle/fidget scheduling.
- Gesture state machine: wave, nod, thinking, celebrate, playful/flirty, laugh, comfort, listen, phone and heart reactions.
- Browser text-to-speech with visible speaking state and mouth/body motion.
- Optional browser speech recognition when available.
- Real-web-only smartphone state retained from v0.7.
- JSON API for avatar events and visual state.
- Responsive desktop/mobile dashboard shell.
- Existing Cognitive Integration, skill registry, multimodal attachment context, release gates and self-development safety remain intact.

## Important architecture boundary

The current `/api/chat` handler is a deterministic development adapter used to prove the full ChatBox -> avatar -> speech loop. It does **not** pretend the production Cognitive Core language-model transport has already been connected. `ZoeVisualRuntime` is the stable bridge where that transport should be attached.

Current registered skill families include Zoe Animation Studio, ZoeVoiceGen, ZoeForge, live web research, and multimodal file understanding. Their manifests/contracts remain part of ZoeOS; production engines continue to be integrated behind the single Zoe interface.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/ONE_APP_ARCHITECTURE.md`, `docs/architecture/AVATAR_RUNTIME.md`, and `tests/smoke_test_v080_ui.py`.
