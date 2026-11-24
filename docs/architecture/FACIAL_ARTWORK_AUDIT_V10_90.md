# ZoeOS v10.90 — Existing Facial Artwork Audit and Next Actions

**Status:** Repository audit; no source artwork modified.

## Verified existing assets

The current `main` branch already contains a substantial facial cleanup handoff at `zoeos_ui/assets/live2d/zoe/facial-cleanup/`.

### 29-source cleanup package

- 29 original facial JPEGs are retained unchanged under `originals/`.
- 29 transparent full-canvas 1280 × 960 PNG mattes exist under `cleaned/`.
- Cropped derivatives exist under `cropped/`; their source-space offsets are recorded in `cleanup-report.json`.
- `bundle-manifest.json` records hashes for the package files (excluding itself).
- `facial-originals-contact-sheet.png` and `facial-cleanup-preview.png` provide review material.
- The cleanup report marks the assets as cleaned source layers pending alignment and keyforms, with `aligned_to_model: false` and `runtime_ready: false`.

The matte review accepts the fourth-pass cleanup for its scoped handoff: original source hashes are preserved, deep trusted interior RGB is unchanged, native dimensions and feature positions are retained, and enclosed highlights/sclera/teeth remain opaque. The review explicitly describes the recovered exterior alpha as an estimate, not lossless recovery.

### Six-layer head reconstruction

The existing `head-layers/` package contains:
- `Face_Underpaint.png`
- `Eye_Viewer_Left.png`
- `Eye_Viewer_Right.png`
- `Brow_Viewer_Left.png`
- `Brow_Viewer_Right.png`
- `Mouth_Closed.png`
- `Neutral_Recomposed.png`
- `Head_Layer_Proof.png`
- `ZoeOS_Facial_Head_Layers.psd`
- five corresponding inpaint masks and `head_layers_report.json`

The package README reports that the neutral recomposition matches the cleaned head in every RGBA pixel, including when the six PSD layers are independently decoded. This is a source-space recomposition result, not proof of alignment to the full-body model or runtime readiness.

## Known limitations that must remain visible

1. The 29 source mattes have not been registered to a common model; source variants are not assigned anatomical sides unless explicitly established.
2. Four closed-lid skin-patch sources are clipped by their original canvas boundaries. Closed-flat variant A retains a connected neighbouring bottom strip. These missing outlines cannot be recovered by background matting.
3. The matte review notes visible edge-quality trade-offs and accepts the fourth pass only for the scoped source-cleanup handoff.
4. The six-layer head package is a neutral head reconstruction, not a complete eye rig: iris/pupil/highlights, sclera, upper/lower lids and lashes are not yet independently authored production layers.
5. The mouth is currently a closed-mouth feature layer, not a complete cavity/teeth/tongue/lip rig.
6. No blink, gaze, speech or expression keyforms are qualified for runtime.
7. No compiled Cubism model or production activation is established by these assets.

## Next implementation sequence

### Gate A — inspect and register existing work
- Use the existing PSD, neutral recomposition, source contact sheet and reports as inputs.
- Record a canonical face-to-model registration transform and landmark review.
- Determine anatomical left/right from the canonical face, retaining the existing viewer-left/viewer-right labels until human review approves anatomical mapping.
- Do not regenerate the 29 mattes or overwrite the six-layer PSD.

### Gate B — expand feature separation
- Separate sclera, iris, pupil and highlights from existing eye artwork where source pixels support it.
- Author upper/lower eyelid and lash layers using supplied open/closed references.
- Resolve clipped eyelid outlines only through explicit hand-authored contour work; record painted regions and obtain visual review.
- Expand the mouth into cavity, lip, teeth and tongue components only where supported by the supplied mouth references.
- Keep unsupported parts marked unavailable rather than inventing source provenance.

### Gate C — qualification
- Recompose neutral face and compare to the existing pixel-identical six-layer proof.
- Review all new layers on dark, mid-gray and checker backgrounds.
- Test blink at gaze centre and extremes; confirm lashes remain attached and visible.
- Test mouth shapes and speech visemes.
- Run browser preview checks and Cubism export/runtime checks separately.

## Source links

- `zoeos_ui/assets/live2d/zoe/facial-cleanup/README.md`
- `zoeos_ui/assets/live2d/zoe/facial-cleanup/cleanup-report.json`
- `zoeos_ui/assets/live2d/zoe/facial-cleanup/matte-review.md`
- `zoeos_ui/assets/live2d/zoe/facial-cleanup/head_layers_report.json`
- `zoeos_ui/assets/live2d/zoe/facial-cleanup/head-layers/README.md`
- `zoeos_ui/assets/live2d/zoe/authoring.json`

## Scope and truthfulness

This audit documents files and findings already present on the default branch. It does not claim new artwork, model alignment, visual review in this task, automated tests, or Cubism export. The existing cleanup and head-layer assets are preserved unchanged.
