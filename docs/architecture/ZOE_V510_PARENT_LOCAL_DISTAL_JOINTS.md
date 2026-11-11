# Zoe v5.10 parent-local distal joint geometry

## The underlying attachment error

The canonical v5.10 archived source is pinned to SHA-256 `8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86`. Its preview source created the moved knee/elbow positions, but then computed distal wrists and ankles with:

```js
const ankleLW=jointWorld(kneeLW,anchors.ankleL,hipLA+rad('kl'));
const wristLW=jointWorld(elbowLW,anchors.wristL,shoulderLA+rad('el'));
```

The `jointWorld(root, child, angle)` helper subtracts `child - root`. Here `root` is **already animated**, while `child` is a **rest-world coordinate**. This mixes two coordinate spaces. At rest the result is correct, so static rest screenshots do not expose the bug. Once parent knees/elbows move the reconstructed calf/hand attachment can drift tens of pixels away.

The correct parent-child world transformation uses the **rest-local vector**:

```js
const distalWorld=(parentCurrent,parentRest,childRest,angle)=>{
  const dx=childRest.x-parentRest.x,dy=childRest.y-parentRest.y;
  return {x:parentCurrent.x+dx*Math.cos(angle)-dy*Math.sin(angle),
          y:parentCurrent.y+dx*Math.sin(angle)+dy*Math.cos(angle)};
};
```

This same correction applies to *both wrists and both ankles*. Distal positions now correspond to the same FK geometry as the rest of the rig. The two-bone IK solver already overrides ankle placement when enabled; the corrected geometry is essential for non-IK fallback, consistent foot positioning, and both hands regardless of leg IK.

## Source preservation / safety

The original source HTML and all 17 aligned RGBA artwork layers are unchanged. `ZoeV510Primary.verifySource()` checks the original HTML SHA-256 first. A narrowly scoped, fail-closed **in-memory patch** then replaces exactly four old expressions, inserting one verified helper. A second browser SHA-256 of the patched HTML must match `517748e32feaa4d2caf064f0136a067dcb6f74bfb088a5b93257906faab3bc5f` before the existing sandboxed foot-lock, pixel probe and anatomical smoothing adapters are attached. Any unexpected source content or hash mismatch returns to the old painted-recovery renderer rather than executing an unchecked patch.

## Actual visual results (one controlled Chromium example)

Source: 700×1000 original v5.10 art, identical bent angle pose, native arm and leg sprites, with experimental full-leg IK disabled to isolate the distal chain. Ratio below is the fraction of opaque pixels (alpha >120) within a 12-pixel radius around the **correct FK wrist/ankle pivot**. This is attachment **coverage**, not a human anatomy score.

| Location | Old mixed-space position | Corrected parent-local position |
|---|---:|---:|
| Left ankle | 0.880 | **1.000** |
| Right ankle | 0.857 | **1.000** |
| Left wrist | 0.667 | **0.893** |
| Right wrist | 0.664 | **0.955** |

The source image at the neutral rest pose was pixel-identical before/after. The bent-pose raster comparison visibly places hands at forearm ends and feet at calves instead of leaving detached limb pieces.

The new browser acceptance uses the same controlled pose on the real SHA-verified primary iframe, restores the live state after sampling, and fails unless both ankle FK neighbourhoods have alpha coverage above 95% and both wrist neighbourhoods above 82%. The dedicated Node tests verify unchanged source SHA, deterministic exact-lines replacement, corrected HTML SHA, rest invariance and world-space FK geometry.

## What this does not fix

This is **correct joint placement, not complete skin painting**. The original v5.10 art has limited proximal hip/thigh overlap and circular knee/shoulder colour transitions, especially in big bends. The existing reversible 13-joint skin smoothing does not generate new anatomical geometry. Further work is needed for textured, overlapping proximal connectors, anatomically consistent side/back turnarounds, full head rotation (not neck stretch), and actual foot-contact gait quality. No independent Mac deployment is performed by this repository change.
