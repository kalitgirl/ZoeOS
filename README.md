# ZoeOS v0.8.1

ZoeOS is one application with one primary ChatBox and one persistent Zoe avatar. Cognitive Core selects and chains internal skills so the user asks Zoe what to do without switching between separate applications.

Current registered skill families include Zoe Animation Studio, ZoeVoiceGen, ZoeForge, Live Web Research, and Multimodal File Understanding.

## v0.8 Skill Extensibility

New Zoe abilities are discovered from validated manifests under `skills/`. Adding a valid skill no longer requires editing the central registry.

Every skill must preserve the single-ChatBox interface, declare its inputs, outputs, permissions, internet requirements and tests, and pass manifest validation before ZoeOS registers it.

See `SKILL_MANIFEST_SCHEMA.json` and `skills/README.md`.

## v0.8.1 Visual Avatar Shell

v0.8.1 adds the first executable ZoeOS visual shell and persistent animated Zoe runtime while preserving the v0.8 automatic skill-discovery architecture.

Zoe now has a semantic state model for emotion, attention, gestures, speaking and safe UI anchors. The browser shell keeps Zoe visible as the workspace changes, lets her relocate between safe positions, supports drag-and-snap placement, drives idle/fidget reactions and gesture states, and exposes speech state to the renderer.

The current renderer uses approved canonical Zoe reference art from the v1.0 character package. It is a lightweight working 2D puppet, not a replacement character and not yet the final Live2D/Spine/3D production rig.

### Run the working shell

Requires Python 3.10+ and no third-party packages for the shell itself.

```bash
python run_zoeos.py
```

Then open:

```text
http://127.0.0.1:8765
```

The bottom ChatBox remains the primary interaction surface. Development commands such as `hello Zoe, wave`, `think about this`, `celebrate`, `move left`, and `move right` exercise the complete ChatBox -> avatar -> speech loop.

### Working in v0.8.1

- One primary ChatBox across the application.
- Zoe remains visibly present while changing ZoeOS workspaces.
- Safe-anchor movement with animated relocation and drag/snap positioning.
- Gesture states for wave, nod, thinking, celebration, playful/flirty acting, laugh, comfort, listen, phone and heart reactions.
- Browser text-to-speech with visible speaking and mouth-motion hooks.
- Optional browser speech recognition where the browser exposes it.
- Real-web-only smartphone state preserved from v0.7/v0.8. A fake searching-phone animation remains forbidden.
- Renderer-neutral `ZoeVisualRuntime` bridge ready for a later Live2D, Spine, Rive or 3D rig.
- v0.8 automatic skill discovery and manifest validation remain intact.

### Production boundary

`POST /api/chat` currently uses a deterministic development adapter so the full interface, avatar state and speech loop can run without pretending the production Cognitive Core language-model transport is already attached. `ZoeVisualRuntime.chat()` is the connection point for that transport.

The current avatar movement is a working 2D puppet implementation. Independent skeletal arm/hand movement, true leg-by-leg walking, eye aim/blink layers, hair and clothing physics, and phoneme-accurate visemes belong to the next high-detail renderer layer. The semantic contracts for those behaviours are already separated from the renderer so that upgrade does not require rebuilding the ZoeOS interaction architecture.

See `ZOEOS_SYSTEM_MANIFEST.json`, `docs/architecture/AVATAR_RUNTIME.md`, `character/ZoeOS_Character_Manifest_v1.0.json`, and `tests/smoke_test_v081_avatar.py`.
