# Live2D runtime foundations

Three renderer-neutral modules prepare ZoeOS for a reviewed Cubism model and
authored animations. They are available as browser UMD modules and CommonJS
modules. The motion sampler now powers a separately labeled genuine Cubism
preview in the GUI authoring panel. Production package import and wardrobe
activation remain pending. The persistent painted renderer and Zoe's
voice/language remain unchanged.

| Module | Browser global | Responsibility |
| --- | --- | --- |
| `zoeos_ui/web/live2d-package.js` | `ZoeLive2DPackage` | Validate an export, load bounded dependencies and enumerate an actual Core model |
| `zoeos_ui/web/live2d-motion.js` | `ZoeLive2DMotion` | Sample authored parameter curves and manage playback sessions |
| `zoeos_ui/web/live2d-wardrobe.js` | `ZoeLive2DWardrobe` | Validate independent clothing/equipment and commit completed transitions |

## Earlier draft playback

The [draft playback package](../../zoeos_ui/assets/live2d/zoe/draft-playback/README.md)
adds three small authored Motion3 clips: breathing, an affine head dip/tilt and
hair sway. The GUI preview loads the earlier qualified MOC3 and original
textures through a project-owned Core/WebGL adapter. Core 6.0.1 must be
installed separately; the server verifies its exact hash before serving it.
Core and SDK renderer code are not bundled.

`zoeos_ui/web/live2d-core-preview.js` (`ZoeLive2DCorePreview`) owns the actual
Core model and WebGL drawing. `zoeos_ui/web/live2d-playback.js`
(`ZoeLive2DPlayback`) loads the reviewed draft dependencies, blends the motion
sampler's parameter tracks and manages the authoring panel's playback clock.
`zoeos_ui/live2d_core.py` serves only the separately installed qualified Core
bytes and reports availability without exposing the local file path.

The adapter reads actual model tables, permits the existing active controls
and supports this draft's normal unmasked ArtMeshes. Masked, non-normal blend
and offscreen content is outside its supported profile. All six reserved
facial controls remain disabled. Preview loading, pause, reset, interruption,
hidden-state handling and reduced motion do not activate the draft as the
persistent avatar or satisfy the latest-likeness import contract below.

## Model import and ownership

`importPackage({manifest, canonical, registry, origin, fetchBytes, createModel,
validateMotion, signal})` accepts a separate `cubism-runtime` export manifest,
the canonical character manifest and approved source registry. The export must
identify Zoe and include the hashes of every current likeness reference. An
earlier source-only authoring draft cannot satisfy this latest-likeness import
contract. Source hashes establish provenance, not visual similarity.

Model references must be standard Cubism Version 3 data under the same-origin
`/assets/live2d/zoe/` directory. The importer checks dependency paths, declared
hashes, byte limits, JSON references and actual parameter/part IDs. PNG headers
and MOC headers are preliminary checks; adapters still need real texture decode
and Core consistency checks. Physics, expressions and pose references receive
identity checks, not a replacement for the SDK's complete format handling.

`fetchBytes(url, {signal})` returns an ArrayBuffer or typed array. The Core
adapter must implement `createModel(mocBytes, {checkConsistency: true, signal})`
and return `{model, consistencyChecked: true, dispose}` after a successful
consistency check. Its model exposes the Framework parameter/part enumeration
methods used by `enumerateModel()`. Enumerate existing IDs before binding them;
the Framework's lookup for an unknown ID can fabricate an index. If creation
rejects after allocating a native resource, the adapter owns that cleanup.

A successful import returns an owned model, immutable dependency metadata,
enumerated IDs/ranges, bindings, copied file bytes and an idempotent `dispose()`.
Failures after model creation dispose that model. Imports never replace the
active renderer. Their `activation_ready` and `visual_identity_verified` values
remain false until a separate actual-render review validates likeness, joint
coverage, facial parts, base independence and motion quality. Artifact hashes
bind review claims to exact bytes; metadata alone cannot establish those facts.

## Motion playback

`createPlayer({parameterIds})` requires IDs enumerated from the actual model.
`play(document, {id, loop, weight})` validates a Version 3 motion before replacing
playback and returns a unique session token and completion promise.
`update(dt, {paused, hidden, reducedMotion})` returns ordered parameter blend
tracks, events and completions. The host applies those tracks, clamps values
using actual model ranges and updates Core once from the existing avatar clock.
Paused or hidden updates do not advance time. A non-looping terminal sample is
returned before completion, so the host can apply the last pose before handling
that receipt. Interruption/cancellation settle each session once.

Linear, Bezier, stepped and inverse-stepped curves are supported. Unrestricted
Bezier time is inverted numerically; restricted exports use elapsed fraction.
Crossed control handles within the segment's time interval are accepted, and
frame-rounded restricted handles do not require exact thirds. Out-of-interval
time handles are outside this sampler's supported profile. Loops wrap at the
declared duration and fade in once per session; SDK loop-end correction is not
implemented here. Per-curve fade weights use sine easing. Excessive event
updates fail atomically and require smaller host deltas.

Only `Parameter` targets are supported by this module. An SDK adapter must
handle `Model` effects, `PartOpacity`, expressions, blink/lip effects, physics,
pose and rendering. This is not a full replacement for the SDK motion manager.
The numerical playback functions do not author a motion library. The separate
draft playback package now supplies the three limited clips described above;
full actions and facial animation still need authored artwork and keyforms.

## Wardrobe and equipment

`validateCatalog(catalog, resources)` requires an actual imported model's IDs,
loaded base art, independent overlay records and loaded authored motions.
The eleven wearable slots cover upper outer/mid/inner, lower outer/inner,
headwear, eyewear, footwear outer/inner, handwear and neckwear. Equipment uses
separate stable attachment records. Garment stacking and attachment IDs are
validated; `contains_base_skin: false` still requires authoring review.

`createController(catalog, resources)` exposes capabilities, committed state,
composition and transitions. `begin(command)` starts a validated transition.
The host advances it with the same playback delta and calls
`complete(token, motionId)` after the matching motion's terminal pose has been
applied. State commits only after the declared duration and matching receipt.
Cancellation or interruption preserves the previously committed wardrobe.
Unavailable artwork/motions produce blockers without changing it.

Composition always preserves base-part visibility and opacity. Overlay motions
cannot target base visibility/opacity, protected base parameters or another
item's parts. Composition describes committed state; during a put-on transition,
the adapter must draw the incoming item using the transition and authored motion,
without overwriting that motion's opacity every frame with the committed plan.
The controller does not draw clothing or prove that a rendered
put-on/take-off transition looks correct; the renderer and authoring review own
those responsibilities. There is no production clothing catalog yet.

## Validation and remaining authoring

Run `node --test tests/live2d_motion.test.js tests/live2d_package.test.js
tests/live2d_wardrobe.test.js`. These suites exercise mathematical curve values,
malformed exports, ownership/abort behavior, real-ID admission, layer protection
and interrupted transactions. Small test fixtures are not Zoe artwork or clips.
The runtime CI runs these suites alongside existing avatar checks.

The requested latest-likeness nude model still needs a matching neutral master,
painted concealed surfaces, independent facial features, articulated hand poses,
reviewed clothing/equipment, rig keyforms and authored motion exports. See
[the artwork brief](../../character/live2d/STYLIZED_BASE_BRIEF.md) and
[authoring guide](LIVE2D_AUTHORING.md). The earlier 24-layer draft is separate
from that pending artwork and must retain its draft status.

The registered `zoeos-facial-parts-v1` inventory now holds 29 unique sources from
38 submissions: 15 mouth states, six closed eyelids, two iris images, four open
eyes, one combined brow image and one face with painted features. These provide
actual facial artwork for the next pass. Transparency, alignment, under-feature
coverage, independent subdivisions, clipping and keyforms remain pending. GUI
selection opens `Mouth_Base` for mouths and `Face_Base` for other facial sources
for comparison; it does not alter the earlier 24 layers, compiled draft or six
inactive facial controls. The requested latest neutral artwork remains pending.
