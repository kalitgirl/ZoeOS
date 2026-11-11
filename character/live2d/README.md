# Zoe Live2D authoring draft

This directory contains the build recipes and handoff notes for a layered Zoe rig.
The transparent cutouts and preview controls are a **draft authoring package**.
They are not a completed Cubism model. A separate genuine `.cmo3`/`.moc3` draft
export of these earlier layers is now available under
[`export-draft`](../../zoeos_ui/assets/live2d/zoe/export-draft/README.md).
That export does not supply the latest likeness or missing facial/joint artwork,
and it is not activated in the main UI.

The draft uses the owner's approved **base skin model**,
`zoeos_ui/assets/approved/zoeos-character-full-body-front-black-background.jpg`.
The source crop is `[215, 200, 450, 1024]` (`x, y, width, height`). Connected
black background is removed to make the cuts transparent; the visible painted
face, hair, body and accessories retain their source pixels. The original JPEG
remains unchanged. The approved sheet and anatomy JPEGs supply additional
authoring references. Zoe's identity has not been regenerated.

The shared canvas is 450 × 1024. Individual PNGs are cropped to their painted
`bounds`; place each at its recorded `(x, y)` origin to reconstruct the aligned
canvas. The layered PSD stores those positions directly.

The generated handoff files are under
[`zoeos_ui/assets/live2d/zoe`](../../zoeos_ui/assets/live2d/zoe/):

- [`zoe-front-draft.psd`](../../zoeos_ui/assets/live2d/zoe/zoe-front-draft.psd):
  24 named source-cutout layers on the aligned canvas.
- [`zoe-front-neutral.png`](../../zoeos_ui/assets/live2d/zoe/zoe-front-neutral.png):
  the neutral transparent composite.
- [`authoring.json`](../../zoeos_ui/assets/live2d/zoe/authoring.json) and `layers/`:
  the draft control contract and cropped transparent PNGs.

The authoring JSON records layer IDs, source provenance, draw order, parent
deformers, pivots, draft meshes and parameter keyforms. Meshes and affine
keyforms in this JSON belong to ZoeOS's draft preview format. **Cubism does not
import this JSON as a model.** Import the aligned layered PSD into Cubism Editor
and author Cubism ArtMeshes, deformers and parameter keyforms there.

Stable part names use Zoe's anatomical left/right. In a front view, her left is
on the viewer's right. A profile named `facing-left` describes image direction
and does not redefine her anatomical sides.

The initial cuts include:

- `Face_Base`, `Eye_Left`, `Eye_Right`, `Brow_Left`,
  `Brow_Right`, `Mouth_Base`, `Neck_Accessories`.
- `Hair_Back_Left`, `Hair_Back_Right`, `Hair_Front`.
- `Body_Torso`, `Body_Pelvis`.
- `Arm_Left_Upper`, `Arm_Left_Fore`, `Hand_Left` and their right counterparts.
- `Leg_Left_Thigh`, `Leg_Left_Shin`, `Leg_Left_Foot` and their right counterparts.

These are bare body part cuts with the original hair, earrings and choker.
There is no hat layer or hat control in this base-body draft. The canonical
default wardrobe remains the runtime styling reference; separate outfit art
can be authored over this body. Hidden joint paint, alternate hand shapes,
independent facial subdivisions, hair subdivisions and clothing layers remain
authoring work. Eye/gaze/mouth parameter IDs have empty effects pending aligned
feature layers and keyforms; the preview does not simulate a completed blink
or speaking mouth.

The GUI's **Facial parts** group registers 29 unique sources from 38 submissions:
15 mouth states, six closed eyelids, two iris images, four open eyes, one combined
brow image and one face with painted features. Their IDs and candidate controls
are listed in the canonical manifest's `live2d_authoring.facial_source_parts`.
Use these unchanged opaque JPEGs for transparent feature extraction, alignment,
under-feature face coverage, independent subdivisions and actual keyforms.
Selecting a mouth source opens `Mouth_Base` for comparison; other facial sources
open `Face_Base`, without assuming an eye side. The earlier 24 source layers,
compiled draft and six inactive continuous facial controls remain unchanged.

To rebuild from the unchanged source, run from the repository root with the
authoring dependencies available:

```bash
node character/live2d/build-front-layers.cjs /path/to/playwright
python character/live2d/pack-authoring-psd.py
python scripts/validate_live2d_authoring.py zoeos_ui/assets/live2d/zoe/authoring.json
```

The JavaScript recipe creates the source cutouts and metadata. The Python PSD
step only packages the existing PNG pixels and positions. Its dependencies are
listed in `requirements-authoring.txt`; validation checks the actual PNG and
PSD content and draft control structure, not Cubism compatibility.

To finish the model:

1. Inspect the draft neutral composite against the source crop and the
   [canonical master](../ZoeOS_Character_Master_v1.0.md). Repair cut boundaries
   and paint concealed overlap regions without changing Zoe's identity.
2. Import the aligned PSD into Cubism Editor. Keep the stable IDs, create
   ArtMeshes, assign draw order and build the deformer hierarchy.
3. Split face details and author separate wardrobe parts for
   blinks, gaze, speech, hand poses and outfit changes. Author their actual
   Cubism keyforms, clipping masks and secondary-motion physics.
4. Check combined parameter extremes for gaps and collisions, then export the
   Cubism runtime package and verify it in the ZoeOS runtime adapter.

The detailed hierarchy, facial subdivisions, controls and export checks are in
[Live2D authoring](../../docs/architecture/LIVE2D_AUTHORING.md). Keep the current
painted character available until a validated Cubism export can render her
continuously in the main UI.
