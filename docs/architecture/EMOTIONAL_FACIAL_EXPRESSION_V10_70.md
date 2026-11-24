# ZoeOS v10.70 — Emotional Facial Expression Contract

**Status:** Draft engineering contract; not a production facial rig or compiled Cubism model.  
**Canonical identity authority:** `character/ZoeOS_Character_Master_v1.0.md` and `ZoeOS_Character_Manifest_v1.0.json`.

## Purpose

Define a renderer-neutral expression layer that can drive the browser preview and a future Live2D/Cubism model without changing Zoe's cognitive state contract or canonical appearance. Expressions are performance overlays, not identity changes.

## Source-backed current constraints

The canonical character master requires emotion to persist as state, allows mixed emotions and gradual recovery, and says emotion changes performance and behaviour rather than identity. It also defines the intent pipeline as Perception → Internal State → Intent → Behaviour Selection → Animation/Speech → Updated Physical State → Memory.

The Live2D authoring documentation currently describes the facial source images as opaque, differently scaled state images, not aligned model layers. Existing `Eye_Left`, `Eye_Right`, `Brow_Left`, `Brow_Right` and `Mouth_Base` entries are source cutouts with draft meshes. The eye-open, eye-aim and mouth parameters are reserved Cubism targets marked `requires_paint`, with empty effect lists. They must not be represented as functional production controls until their underlying painted parts and keyforms exist.

## Expression state contract

A facial expression request is a semantic target, not a canned animation. It contains:

- `expression_id`: stable identifier such as `happy`, `curious`, `concerned`, `shy`, `laughing`, or `thoughtful`.
- `intensity`: normalized 0…1.
- `source`: `conversation`, `user_interaction`, `behaviour_intent`, or `manual_preview`.
- `priority`: `idle`, `ambient`, `interaction`, or `safety_accessibility`.
- `transition_ms`: requested blend duration, clamped by runtime policy.
- `expires_at` or an explicit persistent-state marker.
- Optional `gaze_target` and `speech_viseme` references; these are references to existing subsystems, not duplicated controllers.

The expression resolver outputs renderer-neutral channels:

- `brow_left`, `brow_right`
- `eye_open_left`, `eye_open_right`
- `gaze_x`, `gaze_y`
- `mouth_form`, `mouth_open`
- `cheek_raise`, `blush`
- `head_tilt`

All scalar channels are normalized to documented ranges before they reach a renderer. Missing/unsupported channels remain neutral; no placeholder channel may fake a blink, mouth interior, iris, or eyelash.

## Initial expression vocabulary

| Expression | Intent | Facial direction |
|---|---|---|
| `neutral` | baseline | relaxed brows, neutral mouth |
| `happy` | positive acknowledgement | modest cheek raise, soft smile |
| `curious` | investigate / clarify | slight brow lift, attentive eyes |
| `concerned` | comfort / notice difficulty | inner brow raise, softened gaze |
| `shy` | affectionate / reserved | restrained smile, optional look-away |
| `laughing` | genuine amusement | cheek raise and authored smile/eye shapes |
| `thoughtful` | deliberate reasoning | relaxed mouth, focused gaze |

These are semantic targets only. Actual deformation values must be calibrated against approved facial artwork and reviewed; this document does not invent production keyforms.

## Blending and persistence

1. Maintain a persistent base mood separately from a transient expression request.
2. Resolve mixed emotions through weighted channel blending; do not stack incompatible absolute poses.
3. Apply emotional inertia and recovery so transient expressions ease back to the base mood.
4. Blend channels with a continuous easing curve; avoid abrupt jumps.
5. Keep gaze, blink, and speech-viseme ownership in their existing subsystems. The expression layer may suggest targets but must not overwrite active higher-priority controls.
6. User access, accessibility and direct interaction outrank expression and idle performance.
7. A new request cancels or supersedes stale transient work; stale completion events must not restore an obsolete face.
8. Reduced-motion mode must neutralize or shorten nonessential transitions without hiding Zoe.

## Artwork and authoring gates

Before enabling live facial deformation:

1. Align the supplied facial source parts to the selected canonical face and record provenance.
2. Paint underlying face coverage where the existing draft cutouts leave holes.
3. Separate each eye into sclera, iris/pupil, highlights, upper/lower lids, lashes and closed-lid line. Clip iris/pupil/highlights to the eye opening.
4. Preserve lashes as authored parts attached to the eyelid/eye rig so they remain visible through the full blink range.
5. Split mouth into cavity, upper/lower teeth, tongue and upper/lower lips. Author neutral, open, rounded and smile shapes with concealed interiors.
6. Separate brows and cheeks only where the source supports the intended geometry.
7. Compare the neutral composite pixel-for-pixel with the approved source before motion authoring.
8. Create real Cubism warp/rotation keyforms and test simultaneous blink, gaze, expression, head movement and speech.

Do not scale a flattened mouth or eye crop and call it an authored mouth interior, blink, or gaze system. Do not rename ZoeOS draft JSON as Cubism export files.

## Runtime priority

Recommended priority order:

1. accessibility and user access;
2. direct user interaction and explicit attention target;
3. active speech visemes and blink safety;
4. current behaviour intent;
5. persistent mood and transient expression;
6. idle/fidget animation.

When controls conflict, the resolver emits a neutral safe pose for unsupported channels and logs the conflict for diagnostics.

## Acceptance criteria

- Neutral output reproduces the approved face without pixel drift.
- No expression changes canonical facial proportions, age presentation, eye spacing, or identity.
- Blink tests cover full closure and reopening; eyelashes remain visible and attached at every sampled frame.
- Expression blending is continuous and interruptible.
- Simultaneous gaze, blink, head motion and speech do not fight over the same channel.
- Unsupported/unpainted channels remain neutral and are clearly reported as unavailable.
- Reduced-motion and high-contrast/accessibility modes are respected.
- Tests distinguish numerical/controller checks from actual rendered visual review.
- Browser preview and compiled Cubism model are separately qualified; passing one does not imply the other is ready.

## Non-goals for this milestone

This contract does not claim that facial artwork has been separated, that the reserved Cubism parameters work, that the Live2D model is compiled, or that a visual build has passed. Implementation follows only after artwork gates and integration tests are satisfied.
