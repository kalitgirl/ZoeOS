# ZoeOS v10.80 — Facial Layer Separation Work Package

**Status:** Source-backed production-art handoff specification. It acknowledges existing v0.13 source-derived facial assets; it does not claim native Cubism ArtMeshes, deformers, keyforms, or a compiled model.

## Canonical source and existing production artwork

- Canonical identity: `character/ZoeOS_Character_Master_v1.0.md` and companion manifest.
- Approved base source: `zoeos_ui/assets/approved/zoeos-character-full-body-front-black-background.jpg`.
- Existing aligned canvas: 450 × 1024; source crop `[215, 200, 450, 1024]`.
- Existing v0.13 authoring deliverable: `Zoe_BaseBody_Studio_v0.13.0.html` and `Production_Art_Polish_v0.13.md` in the user's project files.
- v0.13 reports 18 refined source parts, 30 polished facial states, 11 overlap extensions and 211 authoring layers. Its validation summary reports v0.13 art 6/6, v0.12 regression 5/5, v0.11 regression 5/5, asset regression 5/5, core rig 14/14, and desktop/tablet/mobile browser smoke with Canvas2D fallback.
- v0.12/v0.13 art notes describe source-derived sclera, iris, pupils, highlights, dark liner/lash pixels, brows and closed-mouth lip/line pixels. v0.13 further constrains eye masks geometrically and includes polished eyelid/brow states plus open-mouth/viseme artwork.
- The v0.13 visible neutral authoring composite is reported pixel-exact against the approved source. New v0.13 facial and overlap parts are hidden rigging alternatives until explicitly bound in Cubism.
- The v0.13 studio explicitly states that native Cubism ArtMeshes/deformers/export still require Cubism Editor. Its capability flag `nativeCubism` is false. It also notes that the new parts are alternatives, not yet bound into a native Cubism model.

**Correction to earlier draft wording:** It is inaccurate to say no source-derived facial layers exist. Source-derived parts and polished states already exist in v0.12/v0.13. The remaining task is to inspect and qualify those existing assets, improve/complete any missing coverage, and bind them into the actual target renderer—not restart extraction from scratch.

The earlier v0.11/v0.12/v0.13 packages and approved source files remain immutable. Never overwrite the approved original or silently substitute regenerated facial artwork.

## Existing artwork to reuse first

Use the v0.13 source-derived package as the first-choice input:
- `layers/face_source_parts_v2/` — refined source-derived feature parts.
- `layers/face_polished_states_v2/` — polished eyelid, brow and mouth/viseme alternatives.
- `layers/face_base_v3/` and `layers/face_source_groups/` — face support and grouped source art.
- `cubism_handoff/Cubism_ArtBindings_v0.13.json` — current binding/handoff definitions.
- `Zoe_Cubism_Authoring_v0.13.ora` and `Zoe_Cubism_Authoring_v0.13.psd` — editable authoring documents.
- `VALIDATION_SUMMARY_v0.13.json` — existing validation evidence.

Treat these path names as paths within the v0.13 deliverable. Verify the actual archive/files before editing; the standalone HTML manifest alone is not proof that every referenced path is separately present in the current checkout.

## v10.80 work sequence

1. Locate and unpack the exact v0.13 deliverable and its ORA/PSD/handoff assets. Record archive/file hashes and preserve the original.
2. Inventory the 18 source parts, 30 polished states, 11 overlap extensions and 211 authoring layers against their actual files and manifest entries. Report missing paths instead of assuming the manifest is complete.
3. Inspect the existing neutral composite and verify the documented pixel-exact claim with an independent image diff against the approved source crop.
4. Inspect source-part alpha masks and boundaries for contamination, missing underlay, duplicate features, lash continuity and eye/mouth alignment.
5. Reuse the existing source-derived eye, iris, pupil, highlight, liner/lash, brow and mouth artwork. Create new pixels only for documented missing/hidden regions, and record whether copied, extrapolated or hand-painted.
6. Keep anatomical left/right mapped to Zoe's own sides, not the viewer's. Preserve source mapping and registration transforms.
7. Verify that eye-open/partial/closed states retain eyelashes through full closure and gaze extremes. Check independent wink.
8. Verify mouth neutral/open/rounded/smile and A/E/O/U/M/F/L visemes; inspect cavity, teeth and tongue coverage where present. Do not invent unsupported interior artwork.
9. Update the v0.13 ArtBindings only after asset inspection and visual review. Keep unsupported Cubism parameters disabled until actual ArtMeshes/keyforms exist.
10. Import the approved layers into Cubism Editor, author actual ArtMeshes, clipping masks, deformers and keyforms, then export and runtime-test a real Cubism model.

## Required metadata

Each inspected or newly authored layer must retain:
- stable ID and human-readable name;
- anatomical part and character-relative side;
- canvas dimensions, bounds and crop origin;
- original source asset ID and SHA-256;
- mask ID/hash and registration transform;
- content status: source-derived, polished alternate, extrapolated overlap, hand-painted underlay, or approved production layer;
- draw order, clipping/deformer relationship and review status.

Do not label an unreviewed or draft mesh as production-ready. Do not set a compiled model path until a real Cubism export exists and has passed runtime qualification.

## Acceptance gates

Automated:
1. All referenced files exist and match recorded hashes.
2. PNG alpha channels, dimensions and bounds validate.
3. Neutral composite comparison against the approved crop reports changed pixels and region-level differences.
4. Left/right mapping is explicit; duplicate IDs and unresolved sides fail.
5. Clipping masks and deformer references resolve.
6. Blink geometry is sampled from open through full closure at centre and gaze extremes.
7. Reserved controls remain disabled when artwork/keyforms are missing.
8. Original v0.13 and source package hashes remain unchanged.

Human visual review:
- Neutral composite matches approved Zoe artwork.
- Eye contour, iris scale, highlights and lash continuity.
- Full blink and asymmetric wink.
- Mouth shapes and viseme combinations.
- Simultaneous expression, gaze, blink, head turn and speech.
- No holes, seams, duplicated features, skin-colour mismatch or identity drift.

Report browser preview, raster authoring, and compiled Cubism qualification separately. Existing v0.13 browser smoke results do not establish that a native Cubism model exists or passes.

## Explicit non-goals

This work package does not claim native Cubism ArtMeshes/deformers/keyforms or a compiled model are complete. It does not restart facial extraction where v0.13 already supplies source-derived parts. The immediate implementation action is to recover and inspect the exact v0.13 package, verify its assets and pixel-diff evidence, then complete only the missing authoring/binding work.
