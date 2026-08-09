# ZoeOS Avatar Runtime v0.8.1

Zoe remains a persistent part of the one-app ZoeOS interface. The visual shell consumes semantic avatar state from `AvatarActivityController` rather than hard-coding cognitive logic into animation code.

## Runtime path

`ZoeOS event -> AvatarActivityController -> ZoeVisualRuntime -> browser renderer`

The current renderer is deliberately dependency-free and uses the approved Zoe reference art as a lightweight 2D puppet. It supports safe-anchor walking/relocation, speaking motion, a mouth-motion overlay, emotional/gesture classes, idle behaviour, drag-to-reposition with safe-anchor snapping, and a phone prop only for genuine live web retrieval events.

The current v0.8.1 puppet uses whole-character motion for several gestures. `zoe_right_arm.svg` is reserved as the articulation asset slot for the next layered-rig pass. The semantic contract is already renderer-neutral, so a later Live2D, Spine, Rive, or 3D renderer can replace the browser puppet while preserving the cognitive and UI event APIs.

## Core avatar events

- `idle`
- `thinking`
- `typing`
- `wave`
- `nod`
- `point`
- `laugh`
- `comfort`
- `flirt`
- `listen`
- `success`
- `failure`
- `move` with a safe `anchor`
- `emotion` with `emotion` and optional `intensity`
- `speak_started` / `speak_finished`
- real web `tool_started` / `tool_completed`

## Safe anchors

`center`, `left`, `right`, `bottom`, `edge_perch`, `sidebar_lean`, `safe_corner`.

Zoe is never hidden to make room for content. The renderer moves or scales her instead. Secondary workspace navigation deliberately leaves the avatar stage mounted and visually relocates Zoe instead of hiding the home dashboard node.

## Speech

The development shell uses the browser Web Speech API for local text-to-speech when available. This is a transport adapter, not the final ZoeVoiceGen engine. Speech state is still emitted through the same avatar event contract, so ZoeVoiceGen can replace browser TTS without changing the visual shell.

## Chat bridge

`POST /api/chat` currently provides a deterministic development adapter so the full ChatBox -> response -> gesture -> speech loop can be tested without pretending the production Cognitive Core LLM transport is already wired. Replace the adapter behind `ZoeVisualRuntime.chat()` when the production conversation transport is available.

## Production rig boundary

v0.8.1 is a working interactive MVP, not yet the final high-detail skeletal/mesh rig. Production-quality independent arms, hands, eye aim, blink layers, hair physics, leg articulation and viseme-driven facial deformation remain renderer work. They can be added without replacing the state controller, automatic skill discovery, or one-app ZoeOS UI architecture.
