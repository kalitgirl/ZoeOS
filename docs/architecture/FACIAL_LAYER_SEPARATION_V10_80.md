# ZoeOS v10.80 — Facial Layer Separation Work Package

**Status:** Authoring work package and acceptance contract. No new facial PNGs, Cubism ArtMeshes, keyforms, or compiled model are claimed by this document.

## Canonical source and existing package

- Canonical identity: `character/ZoeOS_Character_Master_v1.0.md` and companion manifest.
- Approved base source: `zoeos_ui/assets/approved/zoeos-character-full-body-front-black-background.jpg`.
- Existing aligned canvas: 450 × 1024; source crop `[215, 200, 450, 1024]`.
- Existing authoring package: `zoeos_ui/assets/live2d/zoe/authoring.json`, 24 named source-cutout layers, cropped transparent PNGs and aligned PSD.
- Existing face parts: `Face_Base`, `Eye_Left`, `Eye_Right`, `Brow_Left`, `Brow_Right`, `Mouth_Base`.
- Existing GUI Facial parts collection: 38 submissions / 29 unique originals: 15 mouth states, six closed eyelids, two iris images, four open eyes, one combined brow image and one face with painted features.
- These facial reference images are opaque, differently scaled state images, not aligned production layers. The source face cutout has holes beneath extracted features and requires under-feature face coverage.

The source files and earlier draft remain immutable. Never overwrite the approved original or silently substitute regenerated facial artwork.

## Output package to author

Create a new versioned facial-art package; do not alter the existing 24-layer package in place. Keep all new PNGs on the shared 450 × 1024 coordinate system with cropped bounds and explicit canvas origins.

### Face support
- `Face_Underlay`: reconstructed skin coverage behind all independently moving facial features.
- Preserve the canonical neutral face pixels wherever they are visible.
- Paint only regions concealed in the neutral source and required to avoid holes during movement.
- Record every painted/derived region and its source/reference provenance.

### Eyes — repeat for anatomical left and right
- `Eye*_Sclera`
- `Eye*_Iris`
- `Eye*_Pupil`
- `Eye*_Highlights`
- `Eye*_Lid_Upper`
- `Eye*_Lid_Lower`
- `Eye*_Lashes_Upper`
- `Eye*_Lashes_Lower`
- `Eye*_ClosedLine` (only where supported by the supplied closed-eye artwork)

Do not infer anatomical side from an opaque reference filename or viewer-facing labels. Resolve side by alignment against the canonical front face and record the mapping. Iris, pupil and highlights must be clipped to the sclera/eye opening. Lashes must remain independently attached to the relevant lid/eye contour and remain visible at full closure. Do not fake blinking by compressing or hiding the entire eye crop.

### Brows
- `Brow_Left` and `Brow_Right` must be independently extracted from the combined brow source and aligned against the canonical face.
- Keep source mapping and anatomical-side evidence in metadata.
- Do not mirror one brow unless pixel comparison confirms symmetry is actually appropriate.

### Mouth
- `Mouth_Cavity`, `Mouth_Lip_Upper`, `Mouth_Lip_Lower`, `Mouth_Teeth_Upper`, `Mouth_Teeth_Lower`, `Mouth_Tongue`.
- Use supplied mouth states as shape references only after registration to the selected canonical face.
- Paint concealed cavity/skin coverage where required. Never scale a flattened lip crop and describe it as a mouth interior.
- If a particular component is not visible or supported by the source, mark it unavailable; do not fabricate source provenance.

## Registration and extraction procedure

1. Inventory all 29 unique facial sources by registry ID, original filename, dimensions, SHA-256 and source batch. Preserve opaque originals unchanged.
2. Select the approved neutral front face as the registration target. Record transform parameters for each source image; do not assume equal scale or origin.
3. Align source images using stable facial landmarks: eye corners, pupil centres where visible, brow endpoints, nose centre, mouth corners and chin. Human review is required for anatomical left/right.
4. Create extraction masks with explicit alpha. Keep the unmasked source and mask as separate authoring inputs so cut boundaries can be revised.
5. Create face underlay by painting only hidden/revealed regions. Mark hand-painted pixels distinctly from pixels copied from approved source art.
6. Produce each feature as an independently named transparent PNG in shared-canvas coordinates. Record bounds, transform, source IDs, mask provenance and SHA-256.
7. Reconstruct a neutral composite in original draw order. Compare it to the canonical crop before any motion is authored.
8. Review at native size and enlarged detail. Reject visible seams, duplicated lashes, shifted pupils, changed eye proportions, altered lip placement, colour mismatch or face-shape drift.
9. Import the approved aligned layers into Cubism Editor and create actual ArtMeshes, clipping masks, deformers and keyforms. ZoeOS authoring JSON is not a Cubism import format.

## Metadata requirements

Each new layer record must include:
- stable `id` and human-readable name;
- anatomical part and side, where applicable;
- shared-canvas `bounds` and explicit crop origin;
- original source asset IDs and source SHA-256 values;
- extraction-mask identifier and SHA-256;
- registration transform and landmark-review status;
- `content_status` distinguishing source cutout, registered source, hand-painted underlay and approved production layer;
- draw order, deformer ID, clipping relationship and review status.

Never label an unreviewed or draft mesh as production-ready. Do not set the compiled model path until a real Cubism export exists and has passed runtime qualification.

## Blink and expression authoring gates

- Author independent left/right eye-open keyforms with open, half-closed and fully closed states.
- Test closure at gaze centre and all supported gaze extremes.
- Confirm upper and lower lashes remain attached and visible at every sampled frame.
- Ensure the closed-eye line does not duplicate or obscure lashes.
- Keep gaze, eyelid openness and brow expression as separate controls.
- Author neutral, open, rounded and smile mouth shapes with real cavity/interior layers.
- Test mouth form × mouth openness combinations, including speech visemes, without changing canonical lip placement.
- Preserve eye size, violet iris colour, eye spacing, facial proportions and canonical identity.

## Automated and visual acceptance

Automated checks:
1. Every referenced source, mask and output exists and matches its recorded SHA-256.
2. Every PNG has an alpha channel and valid dimensions/bounds.
3. All feature layers register to the same 450 × 1024 canvas.
4. Anatomical sides are explicit; duplicate IDs and unresolved side assignments fail validation.
5. Clipping masks and deformer references resolve.
6. Neutral composite pixel comparison reports changed pixels and region-level differences.
7. Reserved controls remain disabled if any required artwork/keyform is missing.
8. Existing authoring package and source hashes remain unchanged.

Human visual checks:
- Neutral composite likeness against approved source.
- Eye contour, iris scale, highlights and lash continuity.
- Blink extremes and asymmetric wink.
- Mouth closed/open/rounded/smile shapes.
- Combined expression, gaze, blink, head turn and speech.
- No holes, seams, duplicated features or feature drift.

Automated geometry checks do not replace visual review. Browser preview qualification and compiled Cubism qualification must be reported separately.

## Explicit non-goals

This work package does not claim facial features have already been extracted, underlay has been painted, eyelashes have been visually verified, Cubism keyforms have been authored, or a production model is ready. The next implementation action is source inventory and registration, followed by reviewed transparent layer creation.
