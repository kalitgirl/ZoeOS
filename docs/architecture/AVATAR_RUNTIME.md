# ZoeOS Avatar Runtime v0.8.2

Zoe remains a persistent part of the one-app ZoeOS interface. The visual shell consumes semantic avatar state from `AvatarActivityController` rather than hard-coding cognitive logic into animation code.

## Runtime path

`ZoeOS event -> AvatarActivityController -> ZoeVisualRuntime -> browser client -> WebGL mesh renderer`

The semantic state contract remains renderer-neutral. The current browser renderer deforms the approved canonical Zoe texture itself, so movement does not require generating a different character.

## v0.8.2 mesh renderer

`zoeos_ui/web/rig.js` creates a dependency-free WebGL mesh over `zoeos_ui/assets/zoe_body.svg`. The canonical texture is subdivided into 20 columns by 36 rows and CPU-deformed before each WebGL draw.

Approximate weighted regions currently include:

- head / neck
- torso
- left arm
- right arm
- left leg
- right leg
- side hair

The rig applies breathing and tiny posture drift at idle. Walking alternates legs and opposite arms while adding body bob and hair inertia. Gesture classes then add local deformations around the relevant regions.

This is intentionally an identity-preserving 2.5D mesh, not a new generated Zoe image.

## Gesture and fidget contract

The semantic controller accepts core interaction gestures plus Zoe's canonical fidgets. Current named events include:

- idle, thinking, typing
- wave, nod, point
- celebrate / success
- failure / concerned
- laugh, comfort, flirt / flirty, shy, listen, stretch
- hair play / hair tuck
- sleeve or sweater adjustment
- hat straightening
- pendant touch
- nail check
- weight shift / leg cross-un-cross
- boot swing / boot tap
- arm fold / unfold
- small sigh
- look around / lean inspect
- private smile
- chin on hand

`GET /api/avatar/capabilities` exposes the active anchors, events, gestures and semantic-state fields to clients.

## Safe anchors and persistence

Supported safe anchors are `center`, `left`, `right`, `bottom`, `edge_perch`, `sidebar_lean`, and `safe_corner`.

Zoe is never hidden merely to make room for a workspace. The same avatar stage stays mounted while Home, Projects, Creations, Memory, Tools and Settings content changes. Zoe relocates to a safe anchor instead.

## Speech

The development shell uses the browser Web Speech API for local text-to-speech when available. Speaking state is emitted through the same avatar event contract and drives visible body/mouth motion.

Browser TTS is an adapter, not the final ZoeVoiceGen engine. ZoeVoiceGen can replace the audio transport later without changing the visual state contract.

## Real web retrieval rule

The smartphone prop is driven only by a real `tool_started` event whose `source_kind` is `web` and whose retrieval is active. Offline states and non-web tools do not produce fake searching-phone behavior. Completion or failure removes the prop.

## Fallback and accessibility

If WebGL cannot initialize or the canonical texture cannot be loaded into the renderer, Zoe remains visible through the original static image and CSS fallback gestures. The renderer also respects `prefers-reduced-motion`.

## Chat bridge

`POST /api/chat` currently provides a deterministic development adapter so the full ChatBox -> response -> gesture -> speech loop can be tested without pretending the production Cognitive Core language-model transport is already wired. Replace the adapter behind `ZoeVisualRuntime.chat()` when that transport is available.

## Production rig boundary

v0.8.2 materially improves Zoe beyond whole-character bobbing by independently deforming major body regions, but it remains a single-texture 2.5D rig. A production Live2D/Spine/Rive/3D rig can add artist-authored hand shapes, separate eye/blink layers, brow controls, phoneme/viseme mouth art, true limb occlusion, hair chains and clothing physics. That renderer can replace `rig.js` without replacing the cognitive state controller, skill discovery system or one-app ZoeOS architecture.

The owner's supplied base skin model now has a separate editable layered
authoring draft, described in [Live2D authoring](LIVE2D_AUTHORING.md). Its Settings
preview reads the persistent rig's pose without changing it. A compiled Cubism
model is still pending; the preview's affine keyforms and mesh guides are a
custom authoring format and do not replace a `.cmo3`/`.moc3` export.
