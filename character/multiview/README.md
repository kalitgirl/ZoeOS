# Zoe v5.10 — multi-view rig reference contract (authoring only)

The original owner-provided **Zoe Live2D Character Reference Sheet** has been checked against the current 17-layer 700×1000 v5.10 front rig. It contains six illustrated body views: *front neutral, front with clear arms, left three-quarter, left profile, right three-quarter and back*. These are drawn references, **not** independent RGBA body-part cutouts, Live2D ArtMeshes, or Cubism files. A **right-profile reference is missing**; it must not be fabricated by silently mirroring the left profile (hair, accessories and facial details may be asymmetric).

## Existing resources and provenance

- Owner reference sheet: SHA-256 `881b1146df7da14e44ba88164657501f64a1cf5f2aa544f10f4eb3aabaeda94a`. The extracted 1348×872 turnaround panel has SHA-256 `7b64a96c3c9341af56f8e4ad2c75336559b006afc08f4db9b2d90228c4251806`.
- Current primary front source: `zoeos_ui/assets/zoe-v510-primary.html` SHA-256 `8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86`. The exact 17 aligned layers and provenance are recorded in `character/source_art/zoe-v510/layer_manifest.json`.
- The generated `zoeos_ui/assets/zoe-turnaround.png` is a **separate approximate three-view atlas**, with a provenance note warning about identity approval and mirroring. It is **not** the original owner sheet, a final multi-angle avatar, or an authoritative rig.
- The ZoeForge 3D job includes separate reference/fusion view metadata in `skills/zoeforge/jobs/zoe-nautical-v1/views`. These do not establish working 2D side/back ArtMeshes.
- The older `character/live2d/authoring.json` is a 450×1024 24-cutout draft of a **different source workflow**, not a direct layer replacement for v5.10's 700×1000 17-part rig.

The reference sheet is held in the owner's file Library, not committed to the repository by this PR. A **local downloadable handoff** includes six non-destructive crops with hashes, neutral front pivot map, README and explicit authoring-status labels. Crop bounds and hashes appear in `zoe-v510-reference-contract.json`. Labels `three_quarter_left` and `three_quarter_right` follow the *sheet captions*; their nominal ±45° yaw values are only placeholders pending confirmation of camera orientation. They must not be accepted as calibrated geometry.

## Rest anchors and sidedness

All existing anchor coordinates refer to the current source canvas, origin at top-left, y increasing downwards. **Screen-left** means the viewer's left in front view; it is not always Zoe's *anatomical left*. Current estimated authoring anchors:

| Joint | Screen-left (x,y) | Screen-right (x,y) |
|---|---|---|
| Shoulder | (270,255) | (430,255) |
| Elbow | (248,385) | (452,385) |
| Wrist | (236,505) | (464,505) |
| Hip | (300,479) | (400,479) |
| Knee | (302,695) | (398,695) |
| Ankle | (300,898) | (400,898) |
| Sole proxy | (300,946) | (400,946) |

Head is approximately (350,150), neck (350,230). These are **authoring estimates**, not actual skeletal measurements; calibrate them with source sprite pivots, reference images and rendered motion before binding another view.

## Authoring prerequisites, in order

1. Establish one shared named bone hierarchy (`head → neck → torso/pelvis → upper arm/forearm/hand; thigh/calf/foot`) and common anatomical left/right convention across all views. Preserve v5.10 proportions and identity rather than scaling another drawing to match by eye.
2. Crop or repaint **independent transparent artwork for every visible part** in each non-front view. Repair occluded shoulder, neck, pelvis, hair and joint surfaces. Flat images with background are only source references.
3. Repaint head/eyes/nose/chin for the side and ¾ views, preserving natural eye colours and distinguishable asymmetries. Split front/back hair and hat/accessory depth. Recreate the right profile separately after owner review.
4. Define camera-projected landmarks, mesh vertices, clipping masks, draw order and deformers for each view. Do not misuse one frontal 17-sprite file as a genuine 180° turnaround.
5. Author angle interpolation only after the source parts exist. Test head/eye tracking, shoulder and hip roll, knee/ankle leg IK, standing/walking/sitting/pointing and independent hands at intermediate yaws.
6. Compare source image at neutral and in motion; check joint seam gaps, alpha discontinuity, identity likeness and outfit-layer continuity at all view transitions. Keep Zoe's current front-avatar as the fallback.
7. Run the existing startup, original source checksum, painted-recovery and movement regressions; accept a new angle only if its real pixel assets and complete rig pass verification.

## Fail-closed planning API

`reference-contract.cjs` supplies `validate()`, `previewPlan(yaw)` and `authoringNeeds(viewId)`. It classifies requested yaw into a reference-view *request*, **never** activates non-front artwork or substitutes a mirrored profile. Even a recognised side-view label still returns the current verified front as the only available display view. Nothing in this PR changes main UI rendering, Zoe's motion controller, voice, facial identity or original source assets.

### Release limitation

This is a measurable, non-destructive **multi-angle authoring contract** and reference package—not a completed multi-angle animation. The ongoing geometry/art PRs #406, #408, #411 and #414 are separate and currently unmerged. Their GitHub Actions runners had been failing before executing steps. Do not mark side/back v5.10 support finished on the strength of this reference metadata alone.
