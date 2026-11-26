# Zoe v5.10 — IK-accurate hip and knee connectors

This is the next dependency after **PR #406** (parent-local wrists and ankles). The original source HTML SHA `8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86` and the original **17 aligned RGBA source sprites** remain byte-for-byte unchanged.

## Bug found

The full-leg IK solver already moves the rendered thigh and calf to `solved.knee` and rotates the upper/lower limbs to `solved.upperAngle` and `solved.lowerAngle`. However the v5.10 source still drew several later skin overlays at the raw, angle-only `kneeLW` / `kneeRW` positions and `hipLA` / `hipRA` angles:

- `renderJointSeams` shaded the original raw knee rather than the rendered IK knee.
- `drawSharedConnectors` blended thigh-to-calf pixels at the obsolete raw knee.
- `drawProximalConnectors` blended hip-to-thigh pixels using the original hip input angle even when IK had rotated the thigh differently.
- The separately loaded 13-joint anatomical skin smoothing pass also used raw FK knee/ankle coordinates, despite the main rendered thigh/calf being elsewhere.

The mismatch is not a colour/shading problem. No amount of generic blur can join skin when the painting passes disagree about where the joint is.

## Geometry fix

The source now carries a small per-frame `legRenderPose` with the **actual** IK-rendered hip, knee, ankle and upper/lower rotation for each side, and uses it for every knee seam and both proximal hip connector angles. The 13-joint smoothing adapter now accepts optional `ZoeV510LegRenderPose` centres; when this data is invalid/unavailable it retains the previous finite angle-only fallback.

Original art is checked first, then PR #406's distal-parent patch is verified (SHA `517748e32feaa4d2caf064f0136a067dcb6f74bfb088a5b93257906faab3bc5f`). Only then is this **exact** 9-replacement source transformation made. The patched HTML is hashed again and must match `b1c52ffd62ece0ee20815ba528895a8c3752ff42cad8b6c8e2996e834476bb0d`. Unknown source variants fail closed to the painted-avatar recovery path.

## Real Chromium result

Reproduced on the user's original embedded, fully decoded 700 × 1000 source rig at an asymmetric bent pose with IK and planted-foot stabilization active (the left target uses capped foot correction). The old joint connector was visibly separated from the actual IK knee: 

| Geometry check | Before | After |
|---|---:|---:|
| Left raw-to-rendered knee discrepancy | 28.09 px | 28.09 px (real IK correction remains) |
| Left knee connector-to-rendered knee | **28.09 px** | **0.00 px** |
| Left hip overlay rotation vs rendered upper leg | **0.1406 rad** | **0.0000 rad** |

The corrected animation now places the source-textured seam where the rendered leg actually is. The geometry adjustment is not a mesh/sprite re-paint. Some visible knee cap edges, calf taper and pelvis-to-thigh silhouette mismatches remain. The main body is still a frontal 2D rig; this does not certify multi-angle natural anatomy.

## Tests / staging

- Node verification checks all three exact source SHA-256 fingerprints, exact replacement boundaries, false-input rejection, and the skin-smoothing geometry fallback.
- Browser acceptance uses real v5.10 canvas, turns on IK/contact for a controlled bent pose, verifies `rawToActual >15px`, `connectorToActual<.01px`, `smoothedKneeToActual<.01px`, `hipAngleResidual<.001rad`, then restores the prior pose.
- The project-level runtime, artwork source and recovery checks are unchanged.
- This PR is **stacked on unmerged PR #406**. GitHub Actions for PR #406 terminated at runner startup with zero steps, including retried jobs. Do **not** call this production-tested or merge it independently until the ancestor and its acceptance checks are green.

Next art-focused milestone: repair the *remaining actual source image silhouette* around proximal thigh and calf taper with properly drawn, layered texture extensions. These should be evaluated in front, back, side and ¾ view, not synthesized as a flat skin-colour blob.
