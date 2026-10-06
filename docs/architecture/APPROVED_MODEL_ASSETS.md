# Approved Zoe model artwork

The owner's 26 uploaded images are registered as 25 unique source images in
`zoeos_ui/assets/approved/`. The repeated vulva close-up has one file and two
source-attachment entries. All JPEG bytes, dimensions and backgrounds are
preserved.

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

`binding.parameters` names existing `ZoeRoomMotion` / `ZoeGaitPose` fields,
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
are reserved until independent eyelid, iris and mouth-interior paint exists.
See [Live2D authoring](LIVE2D_AUTHORING.md) for the handoff and validation.

That existing draft uses the earlier uploaded base model and retains its
original likeness. Its PSD, layers and controls have not been replaced by the
latest stylized references. The new likeness set remains source-only, with
`runtime_ready: false`; it has no matching newly authored nude base or rig.

The remaining authoring work is hidden overlap paint, facial/wardrobe
subdivision and real Cubism ArtMeshes/deformers/keyforms. Cubism must export
`.moc3` and `.model3.json` with textures and any physics/motion files before a
runtime adapter can bind that exported model to ZoeOS's existing semantic
state and gesture lifecycle. The draft JSON is a ZoeOS preview format.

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
