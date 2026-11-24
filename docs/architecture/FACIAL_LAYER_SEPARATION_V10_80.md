# ZoeOS v10.80 — Facial Layer Separation Work Package

**Status:** Source-backed inspection and authoring handoff. This specification reuses the facial parts and state alternatives already described by v0.13; it does not claim native Cubism ArtMeshes, deformers, keyforms or a compiled model.

## Verified source facts

- Canonical identity: `character/ZoeOS_Character_Master_v1.0.md` and companion manifest.
- v0.13 embedded front, side and back artwork is 480 × 940, 300 × 940 and 480 × 940 RGBA respectively. The exact embedded PNG bytes and SHA-256 values are recorded in the v10.90 audit.
- `Cubism_ImportManifest_v0.13.json` declares a 480 × 940 canvas, 211 layer entries, and `nativeCubism: false`.
- The manifest's 211 layer count and merged-composite pixel-identical flag are declarations, not independently verified layer files or a completed visual test. The v10.90 audit explicitly lists individual authoring PNGs, PSD/ORA, masks/source parts, blink/eyelash geometry and compiled Cubism as unverified.
- The current Library copy contains the standalone HTML, import manifest and ArtBindings JSON, but not the referenced `layers/`, `cubism_handoff/`, PSD or ORA directories. All 29 external paths in the v10.90 audit remain unresolved in that copy.
- The v0.13 ImportManifest enumerates source-derived parts such as `eye_R/L_sclera_source`, `iris_source`, `pupil_source`, `highlight_source`, `liner_lash_source`, separate brow parts and mouth upper/lower lip and line parts. It also enumerates polished eyelid states (three-quarter, half, quarter, closed), brow states and mouth open/A/E/O states. These are manifest entries pointing to external files; their actual PNG bytes are not present in the current standalone HTML copy.
- `Cubism_ArtBindings_v0.13.json` maps eye openness, eye-ball X/Y, left/right brows, mouth openness and A/E/O/U/M/F/L visemes to named layer IDs. The JSON is a handoff map, not proof that those parts are imported into a native Cubism model.
- The embedded HTML describes its runtime as a deterministic 2D skinning prototype with lightweight facial controls and no native Cubism code.

## Important correction to prior drafts

Do not describe the v0.13 facial art as nonexistent or claim that the 29 facial images mentioned in older notes are the only source. The v0.13 manifest already defines a substantial source-derived facial-part and polished-state structure. Conversely, do not claim the individual parts, 211 PNGs, PSD/ORA or blink geometry have been recovered or verified until their actual files are obtained and hashed.

## Immediate v10.80 work sequence

1. Recover the exact v0.13 output archive or its `layers/` and `cubism_handoff/` directories, plus the matching PSD/ORA.
2. Verify the archive and individual file hashes; preserve the source archive unchanged.
3. Reconcile every manifest entry with an actual file. Report missing files; do not infer their contents from names.
4. Inspect the source-derived eye, iris, pupil, highlight, liner/lash, brow and mouth parts against the embedded 480 × 940 front view.
5. Inspect polished eyelid/brow/mouth states and their ArtBindings references. Confirm anatomical left/right against Zoe's own sides.
6. Verify the neutral composite against the approved front artwork using an independent pixel diff; the manifest's boolean alone is insufficient.
7. Test full blink, gaze extremes and asymmetric wink only after the actual assets are present. Check lash continuity at every sampled state.
8. Verify mouth open/closed and A/E/O/U/M/F/L states with real cavity/teeth/tongue coverage where supported. Mark unsupported components unavailable rather than inventing pixels.
9. Update the ArtBindings only after visual review. Keep parameters disabled when required artwork or keyforms are missing.
10. Import approved layers into Cubism Editor, author real ArtMeshes, clipping masks, deformers and keyforms, then export and runtime-test a native model.

## Metadata and preservation

For each recovered or newly authored layer, record stable ID, part, character-relative side, canvas dimensions, bounds/origin, source file and SHA-256, mask provenance, registration transform, content status, draw order, clipping/deformer relationship and review status.

Preserve the embedded original views, the standalone HTML, the existing manifest and ArtBindings, and the recovered v0.13 archive as immutable inputs. New authoring work must be versioned separately. Never silently regenerate or replace Zoe's approved artwork.

## Acceptance gates

Automated:
- Every manifest path resolves to an actual file and hashes match.
- PNG alpha, dimensions and bounds validate.
- All feature layers register to the 480 × 940 canvas.
- Left/right mapping is explicit; duplicate IDs and missing assets fail.
- Neutral composite pixel diff reports exact changed pixels and regions.
- Clipping/deformer references resolve.
- Blink geometry can be sampled from open through full closure at centre and gaze extremes.
- Reserved controls remain disabled if artwork/keyforms are missing.

Human visual review:
- Neutral composite matches approved Zoe artwork.
- Eye contour, iris scale, highlights and lash continuity.
- Full blink and asymmetric wink.
- Mouth states and visemes.
- Combined expression, gaze, blink, head turn and speech.
- No holes, seams, duplicated features, skin-colour mismatch or identity drift.

Report raster authoring, browser preview and compiled Cubism qualification separately. Existing browser smoke tests do not establish that a native Cubism model exists or passes.

## Explicit non-goals

This document does not claim that the external v0.13 files have been recovered, that blink/lash geometry has passed visual review, or that a native Cubism model is complete. The next actual implementation action is to recover and inspect the external v0.13 asset package.
