# Zoe stylized nude base: authoring brief

The owner requests a neutral **adult nude base**, matching the seven images in
`zoeos-stylized-likeness-v1`. Natural skin shading, adult proportions and this
version's face are part of the requirement. The original JPEGs are registered
likeness references. Matching neutral artwork, transparent part layers and a
new layered PSD have **not been created**. The existing 24-layer skin draft
uses earlier artwork and is a separate authoring draft.

## Likeness references

| Approved asset ID | Role |
| --- | --- |
| `zoeos-reference-stylized-face-front-closeup` | Primary facial identity: eye shape and spacing, violet irises, lashes, brows, nose, lips, cheeks and skin finish |
| `zoeos-reference-stylized-full-body-front-posed` | Primary full-body proportions and hair silhouette |
| `zoeos-reference-stylized-full-body-three-quarter-posed` | Side/three-quarter body proportions and hair length |
| `zoeos-reference-stylized-front-three-quarter-portrait` | Three-quarter face and torso consistency |
| `zoeos-reference-stylized-back-three-quarter-portrait` | Rear/three-quarter face, body and hair consistency |
| `zoeos-reference-stylized-back-three-quarter-portrait-alternate` | Alternate rear/three-quarter proportion check |
| `zoeos-reference-stylized-full-body-back` | Rear hair volume, length and silhouette |

Keep the polished stylized rendering, warm peach complexion, softly shaded
skin, cheek blush, shaped brows, full lips and long dense rose-pink curls.
Check the facial relationships and adult head-to-body proportions against the
references before separating parts. Preserve all seven source files and their
recorded hashes, including their original backgrounds and watermarks.

## Neutral master

Author one frontal, upright figure with a level head, shoulders and pelvis;
even weight on uncrossed legs; flat bare feet; and relaxed separated hands and
arms slightly clear of the torso. Show the full crown-to-toe figure with space
around the hair, fingers and toes. Use consistent neutral lighting and true
RGBA transparency. The base skin must be independent of clothing, stockings,
garters, footwear and accessories.

The references are posed illustrations, not calibrated orthographic views.
They do not show bare feet, covered skin, the scalp beneath the hat or all
concealed joints. Those areas require new artwork. Neutralizing the pose and
removing the heels must preserve limb lengths and the character's proportions.
Record newly reconstructed surfaces accurately in the authoring provenance.

## Layer contract

Use one shared canvas, fixed coordinates and anatomical Left/Right names.
Every part needs appropriate hidden connecting paint before it can articulate.

| Layer family | Independent artwork required |
| --- | --- |
| Body | Torso/chest, pelvis, neck, face/head support, ears and scalp |
| Arm Left/Right | Upper arm, forearm and hand, with shoulder/elbow/wrist underlap |
| Leg Left/Right | Thigh, lower leg and bare foot, with hip/knee/ankle underlap |
| Eye Left/Right | Sclera/opening, iris/pupil, highlights, upper/lower lids, lashes and closed-lid paint |
| Brows | Independent Left/Right brows |
| Mouth | Lips, mouth cavity, teeth and tongue; supported closed/open/smile/rounded shapes |
| Hair | Back, side and front sections, useful root/mid/tip chains and concealed connections |
| Accessories | Optional captain hat, earrings, choker and pendant as removable separate parts |

Reuse existing stable part IDs where the artwork has the same role. Subdivide
facial and hair parts with explicit names rather than stretching a whole eye
or closed-mouth crop. Preserve draw order, clipping relationships and pivots.

Deliver named transparent PNG parts, an aligned editable layered PSD, an
assembled neutral preview and an authoring manifest that distinguishes
extracted source pixels from reconstructed paint. Do not replace the earlier
draft's provenance with these references unless its artwork is actually redrawn.

## Readiness checks

1. Compare the level neutral face with the close-up and the body silhouette
   with the full-body reference at matching scale and orientation. Resolve
   likeness changes before splitting layers.
2. Inspect on white, gray, black and checker backgrounds. Repair dark matte
   fringes, rough contours, stray fragments, accidental holes, duplicate or
   missing fingers/toes and inconsistent lighting while preserving detail.
3. Decode every PNG and PSD layer independently. Check alpha, names,
   placement, draw order and agreement with the assembled neutral preview.
4. Inspect head and limb extremes, including combined poses, for exposed
   joint gaps, clipping errors and stretched facial identity. Add concealed
   coverage where the movement needs it. Keep unsupported controls disabled.
5. Mark artwork ready for rigging only when the independent facial parts and
   connecting paint exist. A real Cubism authoring pass must create ArtMeshes,
   deformers, keyforms, clipping and physics before exporting and validating
   `.moc3`, `.model3.json`, textures and related runtime files.

`live2d_authoring.requested_likeness` in the canonical character manifest
records this requested target. Its artwork, PSD and compiled model remain
null until those deliverables exist.

## Newly supplied facial source parts

The owner has supplied 38 facial images across batches 5–8, registered as 29
unique originals under `asset_set: zoeos-facial-parts-v1`: 15 mouth states, six
closed eyelids, two iris images, four open eyes, one combined brow image and one
face with painted eyes, brows, nose and lips. This is usable painted source
material; the face image is not a blank support layer. The IDs and candidate
controls appear in `live2d_authoring.facial_source_parts`.

Preserve the opaque originals and check each variant against the chosen face's
contour, complexion and feature placement before extracting or aligning it.
Eye-side assignments need verification. Transparency, under-feature skin
coverage, independent eye and mouth subdivisions, clipping and actual keyforms
remain authoring steps. GUI selections open `Mouth_Base` for mouths and
`Face_Base` for other facial sources as a comparison with the earlier draft.
That draft's 24 layers and compiled export are unchanged. The requested latest
neutral nude artwork and layered model remain pending.
