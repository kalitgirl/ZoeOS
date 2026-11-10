# Zoe Rig v5 — foot-contact-aware preview bridge and rest seam coverage

This checkpoint improves the opt-in v5.00 review bridge (PR #394) without altering ZoeOS's primary painted avatar. ZoeOS's authoritative `ZoeGaitPose` already generates distance-driven gait phase and world-space foot endpoints with a contact flag. Previously the preview bridge ignored those values and invented a second walking sine wave using the wall clock, so its v5 feet could swing out of step.

## Changes

- The preview now follows the existing gait `pose.phase`, not a separate clock-derived stride phase.
- When ZoeOS supplies both foot states, each leg's **approximate** v5 hip rotation follows the source foot's relative forward offset, and knee flex distinguishes planted and lifted legs.
- Only a bounded subset of `forward`, `knee`, `lift`, and `contact` is broadcast, never world positions, chat, voice, or private state.
- Missing or malformed gait-foot data yields neutral leg angles rather than guessed extra steps. Pause, stop and opt-out preserve the prior isolated preview behavior.
- **Crucial limitation:** The v5 renderer exposes angle-only joints. Mapping a source foot-contact flag is NOT the same as applying a true world-space lock to v5's rendered feet. Rendered foot sliding can remain until the skinning/deformation renderer is replaced or expanded.

## Source-art overlap measured (rest pose only)

An offline audit with the exact user-supplied `Zoe_Base_2D_Rig(1).zip`, SHA-256 `e4dcb6204c238d5ab2fabb79bdf193b71e153f4e21a5882ebab9f96476d8f7b4`, checked individually SHA-256-verified 700×1000 aligned RGBA layers at the authoring anchors. A 24-pixel-radius disk centered on each joint counts pixels with alpha ≥64 in both adjoining layers. Results are measured **overlap / union**, not visual-quality ratings:

| Joint | Left overlap pixels | Right overlap pixels | Left overlap fraction | Right overlap fraction |
|---|---:|---:|---:|---:|
| Knee | 967 | 905 | 54.14% | 51.13% |
| Ankle | 331 | 301 | 23.34% | 21.26% |
| Elbow | 496 | 593 | 33.83% | 39.83% |
| Wrist | 190 | 180 | 16.24% | 15.65% |

All eight checks found alpha overlap at rest. Wrist and ankle overlaps were relatively small and need targeted motion/visual inspection first.

To reproduce the measured output **with the owner's private ZIP in a checkout**:

```sh
python -m pip install "Pillow>=10,<13"
python scripts/audit_zoe_rest_joint_overlap.py /path/to/Zoe_Base_2D_Rig.zip --radius 24 --output joint_overlap_report.json
```

The ZIP remains owner-controlled and is not committed. The separate v5.00 and v5.10 input archive installation kits remain necessary for the actual previews.

## Acceptance still required before main-avatar activation

1. In-browser v5 preview frames at standing, left stance, right stance, swing, turns and stops.
2. Quantitative rendered sole-position drift during stance, not just input contact flags.
3. Visual inspection of knee/ankle/wrist seams at extremes and multiple view directions.
4. Head, gaze, lipsync, hair and personality motion review against Zoe's canonical character references.
5. Loading and fallback checks when art is unavailable.

Do not infer that rest-pose overlap, pure JS unit tests, or a 2-frame heatmap prove production motion quality. No production renderer switch or deployment is included.
