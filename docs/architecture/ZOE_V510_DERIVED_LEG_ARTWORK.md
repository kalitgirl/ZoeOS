# Zoe v5.10 — source-derived leg artwork extensions (six independent layers)

## Purpose and design lock

The owner-approved Zoe proportion reference and canonical 17 RGBA source sprites remain unchanged. The actual thigh, calf and torso sprites overlap at rest, but their rounded source-art caps can expose small transparent gaps when rotated at hip and knee joints. Earlier texture-feathering alone cannot make absent pixels appear.

This change adds six **separately generated transparent sprites** for the left/right hip, thigh-to-knee, and upper-calf-to-knee joins. Each sprite is generated deterministically by sampling horizontal colour variation from Zoe's own original thigh/calf image; **no flat guessed skin colour, whole-body scale change, facial edit or external image generation** is used.

| Derived sprite | Original source layer | Canvas region (source pixels) | Attachment |
|---|---|---|---|
| hipL / hipR | thigh L/R (indices 10/9) | near original y=476 | Solved hip / upper-leg IK angle |
| thighKneeL / thighKneeR | thigh L/R (10/9) | near original y=702 | Solved hip / upper-leg IK angle |
| calfKneeL / calfKneeR | calf L/R (12/11) | near original y=671 | Solved knee / lower-leg IK angle |

The patches are **separate offscreen RGBA canvases**, each a bounded ~40–80px art layer (not one flattened image). They are drawn with `destination-over` below existing source art, only if the corresponding joint actually bends more than about 5 degrees. Their alpha fades in smoothly over a further 13 degrees. Each patch was narrowed after reviewing rendered before/after images to avoid exaggerated triangular joint wedges. The correction is reversible at runtime with `ZoeV510LegExtensionsSetEnabled(false)`.

## Local Chromium source-art checks (same frame)

A controlled 700 × 1000 Chromium test with original decoded source art and PR #406 / #408 geometry loaded compared the canvas **before and after adding the six derived layers in the same frame**. IK and root contact were disabled to isolate local artwork, and the pose changed only between runs.

| Pose | New visible pixels | Changed facial pixels | Existing alpha pixels lost |
|---|---:|---:|---:|
| Straight standing (0°, 0°, 0°, 0°) | **0** | 0 | 0 |
| Asymmetric bend (hip +30/−22°, knee +45/−38°) | **255** | 0 | 0 |
| Deep bend (hip +45/−40°, knee +55/−50°) | **299** | 0 | 0 |

The new source pixels occur near the thigh/calf joins; the straight rest pose is **pixel-identical** to the unmodified source. This measures safe and localized texture addition, **not** a validated decrease in visible seam gaps or a natural-anatomy quality score.

The review kit contains independently exported cropped transparent PNGs corresponding to the six runtime layers; the GitHub module recreates those layers from the owner-original embedded PNGs without including separate binary files.

## Staging and known limits

- Stacked on unmerged **PR #408** (IK-consistent hip/knee connector positions), itself stacked on unmerged **PR #406** (parent-local wrist and ankle FK).
- Existing original source SHA-256 `8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86`, distal-patch SHA and IK-patch SHA are verified *before* this optional addon is attached.
- If this addon fails, it disables itself without altering the original renderer or the older recovery avatar.
- Does not retopologize a Live2D mesh, reshape the calf taper, create anatomical side/back artwork, or certify natural knee bending. The elbow, wrist, neck and head-turn work is separate.
- Accept only after Node unit and actual source-frame browser tests pass, along with comprehensive runtime, missing-art recovery and cross-browser acceptance.
- Existing GitHub Actions jobs on parent PRs have failed before any steps recorded, and must be restored before merging the stack into `main`.
