# Zoe v5.10 — world-foot sole-proxy calibration (stacked on PR #400)

The source rig uses a **700×1000** full-body canvas. ZoeOS gait endpoints `pose.left.world` and `pose.right.world` represent **ground/sole contact**, while the v5.10 source's `footForwardKinematics()` returns **ankle pivots**. Equating the two would drive a foot up toward its ankle.

## Grounded source-art calibration

Measured against the owner's exact SHA-256-verified `Zoe_Base_2D_Rig.zip` aligned RGBA PNGs and the v5 source's estimated authoring ankle pivots (left `[300,890]`, right `[400,890]`):

| Source foot layer | Alpha bounds on 700×1000 image | Lower 8-pixel opaque-band centroid (alpha ≥64) | Offset from ankle pivot |
|---|---|---|---|
| Screen-left | x=271–326, y=886–950 | x≈300.33, y≈944.60 | (+0.33, +54.60) px |
| Screen-right | x=375–431, y=887–953 | x≈394.81, y≈946.76 | (−5.19, +56.76) px |

Offsets are rotated by the current v5.10 hip+knee angle to approximate the visible sole. This is an **art-derived proxy**, not a verified biomechanical contact landmark. The existing rig's manually tuned heel/toe markers and actual coloured pixels may differ during limb deformation.

## Integration flow

1. `ZoeV510FootTargets` (merged separately in PR #401) converts each ZoeGaitPose world endpoint to coordinates on the native canvas, accounting for the room projection, viewport and existing avatar fit.
2. The parent v5.10 controller forwards only the two bounded, validated sole target coordinates and contact flags with its existing authenticated pose message. It does not send the whole motion snapshot or any chat/voice content.
3. The sandboxed rig computes a rotated ankle-to-sole source-art offset for the selected planted leg, then compares the sole proxy to the projected ground target. Root correction is limited to **36 canvas pixels total and 7 pixels of change per accepted frame**.
4. If both feet are in contact, maintain the previous support. If targets are absent or invalid, the PR #400 contact-only mode remains available. A missing source asset still invokes the legacy painted-avatar recovery.
5. A diagnostic counter in the sandbox reports *kinematic sole-proxy residual* and saturation, not private source positions. The dedicated Chromium primary-avatar check reads this counter without changing the iframe's opaque-origin sandbox.

## Explicit limitations

- **This does not guarantee stationary visible feet** during walking. The reported residual uses a kinematic approximation (ankle plus rotated rest offset), not a segmentation of the rendered sole pixels.
- When a requested contact correction exceeds 36px, a residual is **expected** and flagged as saturated. This preserves reasonable proportions instead of dragging Zoe's whole body far offscreen.
- Double-stance transfer, turning, gait changes, partial occlusion, and ankle seam quality still need frame-by-frame screenshot verification.
- The v5.10 source artwork stays byte-for-byte unchanged and is not a compiled Live2D Cubism model.
- This PR is stacked on the *unmerged* contact integration PR #400 and should not be merged independently of it. The wide painted-avatar browser suite was still pending when this change was authored.

**Next qualification gate:** render at least two complete real ZoeOS navigation cycles, measure the *actual coloured sole pixels* during stance (screen-space drift), compare corrected versus uncorrected runs, and only promote if the correction produces lower drift without new seam gaps or startup regressions.
