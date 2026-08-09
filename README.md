# ZoeOS v0.10.0

ZoeOS is one application with one primary ChatBox and one persistent Zoe avatar. Cognitive Core selects and chains internal skills so the user asks Zoe what to do without switching between separate applications.

Current registered skill families include Zoe Animation Studio, ZoeVoiceGen, ZoeForge, Live Web Research, and Multimodal File Understanding.

## v0.10 Cognitive skill execution

ZoeOS v0.10 adds preflighted skill execution with readiness checks, execution receipts, avatar-aware lifecycle events, and auditable runtime behavior while retaining the single-app, single-ChatBox architecture.

## Neon Dashboard + Character UI

The `feature/neon-dashboard-character-ui` integration brings the approved dark neon purple/pink dashboard direction into the executable local shell. The dashboard now exposes calendar, task, system status, music, notes, mood, wardrobe, chat preview, quick-action and persistent-character surfaces while keeping the canonical Zoe avatar mounted in the main UI.

The runtime remains identity-locked to the canonical Zoe character package under `character/`. Styling, mood and wardrobe UI can change without replacing Zoe's core identity. The approved dashboard concept is recorded in `docs/design/NEON_DASHBOARD_V1.md`.

## v0.8 Skill Extensibility

New Zoe abilities are discovered from validated manifests under `skills/`. Adding a valid skill does not require editing the central registry.

Every skill must preserve the single-ChatBox interface, declare its inputs, outputs, permissions, internet requirements and tests, and pass manifest validation before ZoeOS registers it.

See `SKILL_MANIFEST_SCHEMA.json` and `skills/README.md`.

## v0.8.1 Visual Avatar Shell

v0.8.1 introduced the executable ZoeOS visual shell and persistent animated Zoe runtime while preserving v0.8 automatic skill discovery.

Zoe has semantic state for emotion, attention, gestures, speaking and safe UI anchors. She stays mounted while the workspace changes, relocates between safe positions, supports drag-and-snap placement, and keeps the bottom ChatBox as the primary interaction surface.

## v0.8.2 Canonical Mesh Rig

v0.8.2 upgrades the browser avatar from mostly whole-character CSS motion to a dependency-free WebGL 2.5D deformation rig. The renderer uses the exact approved canonical Zoe texture at `zoeos_ui/assets/zoe_body.svg`; it does not generate a replacement face or character.

The canonical texture is subdivided into a 20 x 36 mesh and deformed every animation frame. Approximate joint regions cover the head, torso, left/right arms, left/right legs and side hair. This gives Zoe visible breathing, posture drift, alternating walking cadence, arm movement, head tilts/nods, leg motion and hair inertia while preserving the approved character artwork.

Canonical gestures and fidgets now have runtime states including wave, point, nod, thinking, celebration, playful/flirty acting, laugh, comfort, listening, shy acting, typing, stretching, hair play, sleeve adjustment, hat straightening, pendant touch, nail checking, weight shift, boot tap, arm fold/unfold, sigh, look-around and private-smile behavior. A static-image fallback remains available when WebGL cannot initialize, and reduced-motion preferences are respected.

### Run ZoeOS

Requires Python 3.10+ and no third-party packages for the local visual shell.

```bash
python run_zoeos.py
```

Then open:

```text
http://127.0.0.1:8765
```

Useful development commands include `hello Zoe, wave`, `think about this`, `celebrate`, `move left`, and `move right`. The gesture dock also exposes direct animation controls. `GET /api/avatar/capabilities` reports the semantic gesture and anchor contract used by the renderer.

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

## Production boundary

`POST /api/chat` still uses a deterministic development adapter. It proves the complete ChatBox -> response -> gesture -> speech loop without pretending that the production Cognitive Core language-model transport has already been attached. `ZoeVisualRuntime.chat()` remains the connection point for that transport.

The current rig is a working 2.5D deformation system, not an artist-authored Live2D/Spine skeletal model. It creates independent approximate motion around major body regions, but the single canonical texture limits true hand articulation, independent eye/blink artwork, detailed mouth shapes, occlusion-aware limb layering and physical hair/cloth simulation. Those can be upgraded later without replacing ZoeOS's state, skill, ChatBox or character-identity architecture.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/AVATAR_RUNTIME.md`, `character/ZoeOS_Character_Manifest_v1.0.json`, `tests/smoke_test_v082_mesh_rig.py`, and `releases/v0.10.0/CHANGELOG.txt`.
