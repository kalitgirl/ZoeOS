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

## Textured mesh review

With the development server running, open `http://127.0.0.1:8765/web/hand-mesh-review.html`. Import a local JSON document shaped as `{"schema":"zoe-hand-mesh-package-v1","draft":<single hand landmark draft>,"mesh":<authored mesh>}`. Use the landmark editor's `hands.left` or `hands.right` entry for the draft. Mesh requires `signs` (one +1 or -1 per digit), `vertices` (each with position [x,y] and weights [{bone,weight}]), and `triangles` (triples of vertex indices). No complete calibrated example is supplied, because the source fingers are occluded. Import is local, limited to 2 MiB and 2,000 triangles.

The preview maps rest texture triangles onto deformed coordinates with clipped affine canvas draws. Neutral, point, wave and relaxed are selectable; wave uses the existing right-hand semantic wave shape for either side as a review pose, not a new live gesture. It refuses the entire deformed pose if the skinning diagnostic reports a collapsed/inverted triangle. Original pixel coverage and strict interior overlap are reported using native pixel centres with alpha > 0. Shared edges are excluded from strict overlap. This does not prove continuous surface coverage, detect deformed self-intersection or eliminate rasterisation seams.

Eight additional synthetic checks were executed against the committed preview module in a JavaScript execution environment, including a mock canvas call trace (not real canvas rasterisation). The page script parsed successfully; full browser execution and actual mesh authoring remain outstanding. Node command: `node --test Zoeanimation/diagnostics/test_hand_mesh_preview.js`. Production rendering is unchanged.

## Source-alpha topology and weight authoring

Open `http://127.0.0.1:8765/web/hand-mesh-author.html` on the development server. The editor verifies the canonical HTML checksum, decodes both hand sprites and creates a shared-vertex two-pixel grid over cells containing nonzero alpha. This retains every visible source pixel at its native resolution, not a new or anatomically segmented texture. The maximum full-sprite topology is 1,936 triangles (44×88); the actual count depends on the sprite alpha. All vertex weights and digit bend directions start unassigned.

Import a landmark pair or single hand calibration JSON; choose one or two bone influences and paint selected vertices with normalised weights. Unfinished work can be exported and reopened as a `zoe-hand-weight-draft-v1` document. Reopening checks positions and triangle indices against regenerated topology. The final review package is available only after landmarks, weights and bend directions pass the existing mesh build validation. It is not production-ready. Import/export is local; no source texture is uploaded or overwritten.

Reference review: the owner's Zoe Live2D Character Reference Sheet.png (1672×941, SHA-256 881b1146df7da14e44ba88164657501f64a1cf5f2aa544f10f4eb3aabaeda94a) includes nail/hand styling. The distinct Stylised Character Animation Reference Sheet.png (1536×1024, SHA-256 ebe7aa78d5ab99da3c3ba18c71789c749104628b400390a4dc823193dac3b33f) includes open, relaxed, fist, point, peace, OK and thumbs-up reference poses. Both were recovered and inspected; neither is a calibrated set of isolated, aligned transparent finger surfaces. No private reference artwork was copied into the repository. Existing Live2D cutouts are a separate draft and are not substituted for the canonical sprite.

Seven Node.js 22 tests passed locally for the topology/weight module, with committed module and test Git hashes matching the tested files. Browser script syntax was checked. Actual canonical mesh generation in a running browser, independent digit masks/occlusion painting, complete calibration and hosted CI remain unverified. The brush is an explicit authoring tool, not automatic anatomical weight fitting.

Run: `node --test Zoeanimation/diagnostics/test_hand_mesh_author.js`.

## Mesh topology quality gate

The mesh author exposes `topology(mesh)`, which checks triangle indices, duplicate faces, zero-area faces, edge incidence, shared-edge winding, connected components and unreferenced vertices. The package export button and complete-package save now require a manifold, consistently wound mesh with no degenerate or duplicate faces and no unused vertices. Multiple disconnected components remain reportable and are not automatically rejected, because transparent sprite cutouts may legitimately form separate islands. Boundary edges are expected around the external silhouette and internal alpha holes; non-manifold edges and same-direction shared edges are not accepted.

Six additional synthetic topology tests passed against the committed author module, for 12/12 authoring regressions total. This is a structural gate only: it does not certify anatomical plausibility, skin-weight smoothness, raster seams, self-intersection or the actual sprite's finger separation. Real source-alpha topology is not yet a calibrated finger surface. The browser export path is parsed but has not been visually exercised in a live browser.

## Visible digit surface ownership

Open `/web/hand-surfaces-review.html` on the running development server. The editor verifies the canonical source SHA-256, decodes both hand sprites, and enables manual pixel ownership painting for the palm and five digits. All source pixels start unresolved. Transparent pixels cannot be painted, and a brush replaces rather than adds ownership. An imported draft can explicitly reveal conflicting bit masks. Export of six full-size transparent PNG data URLs per side requires every visible pixel to have exactly one owner, no labels outside alpha, and a nonempty surface for every part. The RGBA splitter preserves the decoded visible pixel values before PNG encoding; transparent pixels outside each surface are zeroed. Draft import and exports are local only.

Seven regression cases passed against the committed source in a JavaScript execution environment, using the committed test callbacks and a small assertion harness. The Node.js suite is registered in CI, but hosted CI and browser rendering have not been verified. The editor does not recover hidden pixels, infer anatomical boundaries, author underlap, produce a skinned rig, or alter the production character. Exported packages always report renderReady=false. No actual digit masks have been painted yet.

Run: `node --test Zoeanimation/diagnostics/test_hand_surfaces.js`.

## Layered finger binding and grip review

The existing `/web/hand-mesh-review.html` workspace now accepts either a single mesh package or `{"schema":"zoe-hand-layered-package-v1","draft":<single hand landmark draft>,"ownership":<one side's visible pixel ownership>,"meshes":<six named mesh objects>}`. Mesh keys are palm, thumb, index, middle, ring and little. Meshes use the existing authored vertices, triangles and signs format. The importer regenerates masked RGBA layers directly from the checksum-verified source rather than trusting externally supplied PNGs.

The layered binder requires complete visible ownership, complete landmarks, consistent explicit bend signs, valid topology and pixel-centre coverage for each surface. It rejects influences from another digit; palm vertices may only use the palm bone. The preview provides starting/ending pose selectors and a smoothstep transition scrubber. Grip and pinch are provisional planar flexion presets, not verified contact or physical grasp. Default time-based interpolation is 350 ms; the review slider is manual. Each deformed part must pass the existing triangle-collapse gate. The drawing order is palm followed by thumb, index, middle, ring and little: it is a fixed review order, not solved occlusion or a guarantee of seamless movement.

Eight synthetic regression callbacks passed when run against the exact committed JavaScript modules using a small assertion harness. The Node test command is registered in CI; hosted CI and live browser rasterisation remain unverified. No complete real hand calibration exists yet. Hidden surfaces, shared-joint underlap, self-intersection, actual thumb opposition/CMC rotation and fingertip contact remain unresolved. The layered package is review-only and renderReady remains false. Production rendering and canonical artwork remain unchanged.

Run: `node --test Zoeanimation/diagnostics/test_hand_surface_rig.js`.

## Projected fingertip contact and experimental thumb sweep

The mesh deformation result now includes all five calibrated joint chains, including each distal fingertip transformed by the same bone hierarchy. An optional signed thumb CMC screen-plane sweep is limited to ±30 degrees. Zero preserves the previous behavior; it is not three-dimensional anatomical thumb opposition. The layered review forwards the same sweep to all six surfaces.

The contact audit reports thumb/index tip separation, optional index target error and pairwise distal centreline proximity (last two segments per digit). Defaults are two source pixels for fingertip proximity and one pixel for distal segment proximity. Projected crossings can be ordinary depth occlusion; no physical collision, force, grasp or contact is certified. The review slider and optional fingertip overlay expose these quantities without activating the production character. Actual finger masks, landmarks, hidden textures and underlap remain unresolved.

Seven new regression callbacks passed against the committed modules using a JavaScript assertion harness. The Node suite is registered in CI; hosted CI and live browser review remain unverified. Run: `node --test Zoeanimation/diagnostics/test_hand_contact.js`.

## Bounded fingertip IK

The isolated mesh review now supports choosing index, middle, ring or little and clicking a target on the deformed canvas. The solver derives planar rest vectors and calibrated bend signs from the built mesh, uses multiple deterministic cyclic-coordinate-descent starts plus bounded local refinement, and modifies only the selected digit's angle targets. Limits are 90/110/90 degrees at MCP/PIP/DIP. It reports the projected residual in source pixels; the default acceptance tolerance is 0.5 pixels. A target beyond the sum of segment lengths is provably outside the length bound; other failures are reported as not converged, not a proof of impossibility. The preview applies the existing mesh validity gate before drawing, and allows the target to be cleared.

Six synthetic regression callbacks passed against committed JavaScript modules with an assertion harness, including forward-kinematics agreement with the skinning engine, both bend signs, target reach and fixed segment lengths. Hosted Node CI and live browser interaction remain unverified. No thumb IK, collision-aware solving, physical contact, real finger calibration, or production activation is claimed. The projected target and preview status do not certify physical contact.

Run: `node --test Zoeanimation/diagnostics/test_finger_ik.js`.

## Coordinated planar pinch targeting

The review-only pinch solver derives the thumb CMC/MCP/IP chain from the calibrated mesh and matches the existing deformation convention. It uses deterministic bounded coordinate descent and local refinement for the thumb, and the existing finger IK for the index. Each independently targets the same selected source-space point. A successful numerical status requires both residuals and their mutual tip separation to be within the selected tolerance (default 0.5 source pixels). The thumb sweep is limited to ±30 degrees, MCP to 55 and IP to 80. The fixed target is not a solved object grasp or collision-aware optimisation. Failure within the length bound means not converged, not necessarily unreachable.

Select Thumb + index pinch in the mesh review and click a target. The preview reports both residuals and tip separation, and the existing mesh collapse gate still applies. The manual thumb sweep becomes an initial guess in pinch mode. No production renderer changes were made. Six committed synthetic regression callbacks passed using a JavaScript assertion harness; Node CI and browser interaction remain unverified. The coincident-tip fixture is synthetic, not calibrated anatomy. Actual masks, hidden geometry, three-dimensional opposition and physical contact remain outstanding.

Run: `node --test Zoeanimation/diagnostics/test_pinch_ik.js`.

## Coordinated arm-to-fingertip reach

The review-only `arm-finger-ik.js` combines the existing canonical shoulder, elbow and wrist anchors with calibrated local finger rest geometry. It verifies that the hand sprite origin and local wrist coincide with the canonical wrist, then solves a six-joint planar chain using bounded deterministic coordinate descent and local refinement. Shoulder remains outward-facing, shoulder/elbow transport limits are 65 degrees, wrist screen-plane rotation is ±20 degrees, and finger flexion limits remain 90/110/90 degrees. The returned hand transform applies the cumulative shoulder/elbow/wrist rotation around the local wrist. Default numerical acceptance is 0.5 canonical canvas pixels; targets beyond the sum of rest lengths are outside the length bound, while other unsuccessful solutions are reported as not converged.

The isolated hand mesh review has a separate 700×650 canonical-coordinate arm canvas. Import an authored hand package, then select a target on the canvas. It displays the rest chain, solved arm and finger skeleton, angle values and residual; it draws the transformed imported hand only when the mesh deformation gate passes. The schematic is not the production avatar and does not render the canonical upper-arm or forearm artwork. The target solver does not yet compensate for live foot-lock/root translation, actual renderer projection, collision constraints or depth. Six synthetic regression callbacks passed against committed modules in a JavaScript assertion harness, including left/right targets, segment-length preservation and agreement between mesh-local fingertip and full-chain transform. Browser execution and hosted CI remain unverified. Actual calibrated hand surfaces are still required before production use.

Run: `node --test Zoeanimation/diagnostics/test_arm_finger_ik.js`.

## Reach motion playback

The isolated arm review now uses `reach-motion.js` to animate the six-joint chain through reaching, holding and returning. Quintic interpolation provides smooth endpoints with a provisional maximum per-joint rate of 180 degrees/second, minimum segment duration 250 ms and a 450 ms numerical hold. Retargeting and release replan from the last accepted angles without a position jump, but restart the interpolation velocity; velocity continuity during interruption is not certified. Each intermediate pose is tested at intervals of no more than 1/120 second against a caller guard. The review guard uses the hand mesh triangle-collapse test. An unreachable target or guard failure enters blocked state and preserves the last accepted pose. It is not a swept-volume collision or obstacle avoidance solver, and holding only means a projected numerical target is within tolerance, not physical contact.

The review animation uses requestAnimationFrame, pauses when hidden and uses a static solution when reduced motion is requested. Actual browser behavior and performance remain unverified. Eight synthetic regression callbacks passed against the committed source in a JavaScript assertion harness after fixing an endpoint floating-point limit error found by the interruption test. Hosted Node CI remains unverified. Production rendering and canonical artwork are untouched; actual finger calibration and live root-offset compensation are outstanding.

Run: `node --test Zoeanimation/diagnostics/test_reach_motion.js`.
