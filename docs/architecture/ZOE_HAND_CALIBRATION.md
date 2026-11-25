# Zoe v5.10 hand landmark review

Open `/web/hand-calibration-review.html` on a running development-branch ZoeOS web server. This is an isolated authoring workspace; it is not loaded by the production avatar.

The review page verifies the existing canonical source SHA-256 and extracts the two embedded hand PNGs without evaluating the source HTML. It validates their layer dimensions and offers an 8× pixel view for marking 20 digit landmarks plus the existing wrist pivot per hand. Unmarked and occluded joints remain explicitly unresolved. Both hands can be exported together as a draft JSON; no file is uploaded or production art modified.

The source layers are screen-right index 7 (39×86 pixels) and screen-left index 8 (44×88 pixels). These are flattened sprites with overlapping fingers. Their rest appearance cannot establish all hidden joint locations, independent digit surfaces, fingertip offsets or anatomical skinning weights. Do not infer those from the visible outline. The export always sets renderReady to false, even if all landmarks have been marked.

Next authoring gate: inspect higher-resolution source or separately approved hand artwork, resolve occlusion, establish mesh masks and vertex weights, then validate bent and neutral poses against the original character. Do not replace the signed canonical HTML or claim that finger animation is active from the landmark export.

Regression command: `node --test Zoeanimation/diagnostics/test_hand_calibration.js`. Browser visual validation remains pending.

## Experimental mesh authoring foundation

`zoeos_ui/web/hand-mesh.js` exposes `build(draft, mesh)` and `deform(rig, angles)`. It is deliberately not loaded by the production renderer. Build requires all visible or separately calibrated landmarks, an explicit planar bend sign for each digit, authored rest-space vertices, triangles, and one to four unique bone influences per vertex with weights summing to one. The bone tree consists of a wrist/palm root and three bones for each digit (thumb CMC remains fixed relative to the palm; MCP and IP receive the existing thumb flexion channels). UV coordinates derive from the rest sprite dimensions.

Deform applies hierarchical joint rotations and linear blend skinning, using the existing semantic angle limits. It detects triangles whose signed area falls below 5% of their rest area, including inverted and collapsed triangles. That threshold is a provisional numerical diagnostic, not a physical or visual quality metric. It does not detect self-intersections, occlusion or missing texture coverage, nor enforce anatomical skinning constraints on an arbitrary authored mesh. Both build and deform report renderReady=false regardless of the numerical result.

Eight synthetic regression cases were executed against the committed JavaScript source in a JavaScript execution environment: unresolved landmarks, missing bend directions, neutral geometry and UVs, rigid rotation, malformed weights/triangles, invalid flexion, collapsed triangles, and semantic pointing input without source mutation. No actual hand mesh has been calibrated; the tests use synthetic landmark and triangle fixtures. The corresponding hosted Node.js suite is registered, but hosted CI and browser visual review have not been verified.

Run locally: `node --test Zoeanimation/diagnostics/test_hand_mesh.js`.
