# ZoeOS avatar runtime

Zoe remains a persistent part of the one-app ZoeOS interface. The visual shell consumes semantic avatar state from `AvatarActivityController` rather than hard-coding cognitive logic into animation code.

## Runtime path

`ZoeOS event -> AvatarActivityController -> ZoeVisualRuntime -> browser client -> ZoeMotionRig -> painted character renderer`

The semantic state contract remains renderer-neutral. The default browser path
uses `integrated-rig.js`, `room-motion.js`, `gait-pose.js` and
`character-renderer.js`. `ZoeMotionRig` owns the animation clock, placement,
movement, attention, pause, visibility and teardown. The painted renderer uses
the clothed turnaround artwork, with four facing views and a mirrored side.

Walking and running have planted-foot gait behavior in this renderer. Idle
breathing, small head motion and hair lag are also implemented. Wave, point and
thinking use coarse arm/head offsets. These are existing painted-renderer
behaviors; they are not completed motions for the separate skin-model draft.

## Legacy v0.8.2 mesh renderer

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

The semantic controller accepts core interaction gestures plus Zoe's canonical
fidgets. Named events describe semantic intent, not a guarantee that the active
renderer has an independently authored animation for each event. Events include:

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

`voice-output.js` requests ZoeVoiceGen audio through the local voice API when
that backend is ready and otherwise uses the existing browser speech adapter.
It emits speech start, end and cancel events through the shared contract. The
default painted renderer reports `voice: false`: these events do not provide
an articulated speaking mouth. The skin draft also keeps mouth controls
disabled until independent lips, mouth interiors and keyforms exist. A future
Cubism adapter needs an actual audio envelope or visemes alongside that art.

## Real web retrieval rule

The smartphone prop is driven only by a real `tool_started` event whose
`source_kind` is `web` and whose retrieval is active. Completion or failure
removes the prop. Its current drawing is a procedural rectangle; it does not
implement a gripped phone, typing, equipment retrieval or stowing animation.

## Fallback and accessibility

If WebGL cannot initialize or the canonical texture cannot be loaded into the renderer, Zoe remains visible through the original static image and CSS fallback gestures. The renderer also respects `prefers-reduced-motion`.

## Chat bridge

`POST /api/chat` uses the attached cognitive session when configured. The legacy
deterministic adapter remains available for tests without that session. Language
and audio transport stay in their existing modules rather than being replaced
by rig or animation code.

## Production rig boundary

The default painted renderer and legacy mesh renderer remain 2.5D artwork
systems. Production Cubism needs authored hand shapes, separate eye/blink
layers, brows, mouth shapes, limb occlusion, hair chains and clothing physics.
Its renderer should consume the existing `ZoeMotionRig` clock and semantic
state while preserving the cognitive controller and one-app architecture.

Sitting, lying, kneeling, sleeping, complete facial emotion/speech, multi-slot
clothing changes and the requested equipment interactions are not implemented
for the skin draft. Current wardrobe buttons select styling text and button
state; they do not change rendered clothes.

The owner's supplied base skin model now has a separate editable layered
authoring draft, described in [Live2D authoring](LIVE2D_AUTHORING.md). Its Settings
preview reads the persistent rig's pose without changing it. A separate genuine
Cubism export of that earlier draft is available for continued authoring; it
preserves its incomplete art and reserved facial controls. It has not replaced
the default renderer or the pending latest-likeness model. The preview's affine
keyforms and mesh guides remain a custom authoring format. See
[export qualification](../../zoeos_ui/assets/live2d/zoe/export-draft/README.md) and
[runtime foundations](LIVE2D_RUNTIME_FOUNDATIONS.md) for tested scope and the
remaining activation requirements.
