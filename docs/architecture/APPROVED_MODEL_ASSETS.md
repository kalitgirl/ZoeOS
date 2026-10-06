# Approved Zoe model artwork

The owner's 64 uploaded images are registered as 54 unique source images in
`zoeos_ui/assets/approved/`. The repeated vulva close-up and nine repeated facial
submissions share their original files while retaining every source-attachment
entry. All JPEG bytes, dimensions and backgrounds are preserved.

The third upload adds `zoeos-reference-live2d-character-sheet.jpg` as a whole
composite reference under **Reference sheets**. Its
`Reference_Live2D_CharacterSheet` binding covers turnaround, expression,
clothing, face/body part and hair references, plus suggested layer order. The
sheet's internal drawings are part of one opaque JPEG; they are not separate
transparent layers or exported model parts.

The fourth upload adds seven original stylized Zoe likeness references under
**Likeness references**. The registry identifies them with
`reference_set: zoeos-stylized-likeness-v1`. Their studio backgrounds and
KlingAI watermarks remain in the original JPEG bytes.

| Upload order | Descriptive filename |
| --- | --- |
| 1 | `zoeos-reference-stylized-full-body-back.jpg` |
| 2 | `zoeos-reference-stylized-back-three-quarter-portrait.jpg` |
| 3 | `zoeos-reference-stylized-full-body-three-quarter-posed.jpg` |
| 4 | `zoeos-reference-stylized-front-three-quarter-portrait.jpg` |
| 5 | `zoeos-reference-stylized-face-front-closeup.jpg` |
| 6 | `zoeos-reference-stylized-back-three-quarter-portrait-alternate.jpg` |
| 7 | `zoeos-reference-stylized-full-body-front-posed.jpg` |

These images define the requested likeness for a future **nude neutral base**
and layered model. That nude base is still required: registering the references
does not supply the requested artwork. The manifest's
`live2d_authoring.requested_likeness` records
`status: reference_only_awaiting_artwork`, `nude_base_required: true` and null
`neutral_artwork`, `layered_psd` and `compiled_model`. See
[the stylized base brief](../../character/live2d/STYLIZED_BASE_BRIEF.md).

Uploads 5–8 supply 38 facial images under **Facial parts**, identified by
`asset_set: zoeos-facial-parts-v1`. Exact duplicate bytes are registered against
the same source, leaving 29 unique images: 15 mouth states, six closed eyelids,
two iris images, four open eyes, one combined brow image and one face with
painted features. Each original remains an unchanged 1280 × 960 RGB JPEG with
no alpha channel. The GUI shows its source preview, region and named authoring
binding. Eye sides are unverified, so isolated eye images retain variant labels
rather than inferred
anatomical left/right assignments.

The first facial batch (upload 5) contains these ten originals:

| Upload order | Descriptive filename |
| --- | --- |
| 1 | `zoeos-facial-mouth-open-tongue-extended-variant-a.jpg` |
| 2 | `zoeos-facial-mouth-open-tongue-extended-variant-b.jpg` |
| 3 | `zoeos-facial-mouth-closed-variant-a.jpg` |
| 4 | `zoeos-facial-eyelid-closed-curved-variant-a.jpg` |
| 5 | `zoeos-facial-eyelid-closed-curved-variant-b.jpg` |
| 6 | `zoeos-facial-eyelid-closed-flat-variant-a.jpg` |
| 7 | `zoeos-facial-eyelid-closed-flat-variant-b.jpg` |
| 8 | `zoeos-facial-mouth-parted-teeth.jpg` |
| 9 | `zoeos-facial-mouth-closed-variant-b.jpg` |
| 10 | `zoeos-facial-iris-purple-highlighted.jpg` |

The additional batches add 19 unique sources. The registry records the full
descriptive filenames, hashes and every original batch/order mapping.

| Upload batch | Submitted images | New unique sources | Contents and repeated-source mapping |
| --- | --- | --- | --- |
| 6 | 10 | 10 | Order 1: iris variant; 2: two combined brow shapes; 3–4: open eyes with brows; 5: face with painted features; 6–10: open, closed, teeth-smile and extended-tongue mouth states |
| 7 | 10 | 9 | Orders 1–5: closed, extended-tongue and parted mouth variants; 6–7: open eyes with skin patches; 8–9: closed eyelids; 10 repeats batch 6 order 10 |
| 8 | 8 | 0 | Orders 1–8 repeat batch/order 7/8, 7/9, 6/10, 6/5, 6/8, 6/9, 6/6 and 6/7 respectively |

Candidate bindings include `ParamMouthOpenY`/`ParamMouthForm`,
`ParamEyeLOpen`/`ParamEyeROpen`, `ParamEyeBallX`/`ParamEyeBallY`, brow height/angle
IDs and `ParamAngleX`, `ParamAngleY`, `ParamAngleZ`. These are authoring
candidates, not newly enabled controls. The supplied artwork has not yet been
aligned, made transparent or
authored into independent features and keyforms. Closed lids and some open eyes
include skin patches; other open eyes include brows; mouth states combine lips
and interiors; and irises combine pupil and highlights. The supplied face has
painted eyes, brows, nose and lips rather than blank underlying skin. Originals
with nonwhite canvas corners retain
`opaque_background: white-with-edge-content`; other sources also contain partial
neighboring fragments despite white corners. These remain in the originals for
review rather than being clipped to satisfy a blank-border assumption.

The canonical manifest records these source IDs in
`live2d_authoring.facial_source_parts`. Its source inventory is separate from
the frozen earlier draft's 24 layers and compiled export. Registering these
files does not enable the draft's currently inactive facial controls. Selecting
a supplied mouth source opens `Mouth_Base` in the draft inspector; other facial
sources open `Face_Base`, without assigning an unverified eye side. This
comparison selection preserves the original draft pixels and parameter state.

Open **Creations** or **Settings** in the existing ZoeOS GUI and use **Approved
model assets** to inspect the named artwork. Selecting an image previews the
original file and publishes its semantic part and layer name through the
`zoe:model-asset-selected` event. The existing persistent avatar stays mounted
through workspace navigation.

## Registry and code access

`/assets/approved/registry.json` is the shared source registry. The canonical
character manifest points to it through `approved_asset_registry`, and its
`reference_files` records include each registered image. Every registry entry
contains the descriptive filename, display name, content SHA-256, image size,
original attachment provenance, anatomical side where applicable and named
model layer binding.

The browser integration exposes `window.ZoeModelAssets`. Call `load()` before
using `assets()`, `get(id)`, `forPart(semanticPart)` or `select(id)`. For example,
`forPart('left_lower_leg')` resolves the named left lower-leg source and its
`Body_LeftLowerLeg_Front` layer. These names are stable authoring bindings;
front, back and close-up views remain distinct source options.

Earlier `binding.parameters` records name existing `ZoeRoomMotion` / `ZoeGaitPose` fields,
including `motion.yaw`, `pose.breath`, `pose.left.knee` and `pose.right.roll`.
They describe the motion inputs a future layered model adapter should consume.
They are not claims that corresponding Cubism parameters or deformers have
already been authored.

## Live2D authoring status

The GUI registers the artwork for Live2D model authoring and previews it. The
source images are opaque JPEGs; they do not contain independent transparent
layers, joint pivots, a texture atlas or a compiled Cubism model. The registry
therefore records `runtime_ready: false` for every source binding and
`model.compiled_model: null`. The existing painted renderer continues to use its
authored turnaround atlas and geometry.

The supplied front-facing base skin model has a separate 24-layer cutout draft
at `/assets/live2d/zoe/authoring.json`, with transparent PNGs, an editable aligned
PSD, 26 draft deformers and 30 parameter records. Settings → Live2D authoring
previews its restrained keyforms and exports the source files. Its neutral
composition preserves the supplied model's visible pixels. Six facial controls
are reserved pending facial alignment, subdivision and keyform authoring. The
facial uploads now provide mouth, eyelid, iris, eye, brow and face artwork for
that work.
See [Live2D authoring](LIVE2D_AUTHORING.md) for the handoff and validation.

That existing draft uses the earlier uploaded base model and retains its
original likeness. Its PSD, layers and controls have not been replaced by the
latest stylized references. The new likeness set remains source-only, with
`runtime_ready: false`; it has no matching newly authored nude base or rig.

The earlier source draft now has a genuine qualified Cubism export, with
[its measured scope and files](../../zoeos_ui/assets/live2d/zoe/export-draft/README.md).
The remaining authoring work includes concealed joint coverage, faithful facial
alignment/subdivision, wardrobe parts and reviewed keyforms/motions for the
requested likeness. Runtime integration must validate that finished package
before replacing the persistent avatar. The draft JSON remains a ZoeOS preview
format.

Anatomical left/right is the depicted person's side. Cropped leg and thigh
laterality is inferred by comparison with the full-leg pair; the registry keeps
that basis visible. `profile-facing-left` describes the direction in the image,
not the character's anatomical side. The black background on the front
full-body view is retained as supplied.

## Validation

Run the registry/image/HTTP checks and the browser module checks:

```bash
python -m unittest discover -s tests -p 'test_approved_model_assets.py' -v
node --test tests/model_assets.test.js
python -m unittest discover -s tests -p 'test_ui_document_structure.py' -v
node --test tests/painted_room_*.test.js
```

The Python checks decode each image, verify its checksum and source mappings,
and exercise the real HTTP routes. The JavaScript checks exercise selection and
error handling. Existing avatar tests protect the persistent painted presence.
