# Zoe v5.10 — source-calibrated thigh and calf contour binding

## References and design limits
This staged feature uses the owner's existing v5.10 17-sprite source rig and the earlier recovered *Zoe Live2D Character Reference Sheet* (5′10″ / 178 cm, slim-curvy, front/side/¾/back examples). The full-body source rig in the currently shipped app is almost entirely a **front-view** RGBA 2D mannequin. **Do not claim to have generated or validated side/back geometry from its front pixels.** Canonical identity, skull/face, eye colour, hairstyle and body height are untouched.

This is a **local source-art contour improvement**, not a full anatomical reshaping, live Live2D mesh, or fix for all detached joints. The earlier stacked PRs #406 (parent-local hand/foot kinematics), #408 (IK-accurate hip/knee skin positions), #411 (six source-derived underlay textures) remain prerequisites; this feature does not replace them.

## Original, measured sprite silhouettes
The two original cropped thighs have dimensions **88×237** and **92×237**; both calves are **62px wide** and **242/244px tall**. At ~23% down the calf image, source alpha silhouette width was approximately **48px right / 50px left**. The independent full-bend contour variants widen that same sampled row to **51px right / 52px left**, without inventing a flat skin colour. Near the ankle, width changes at most about 1px in the exported example.

## Algorithm and bounds
- Bind only `imgs[9]`, `imgs[10]`, `imgs[11]`, `imgs[12]` to the four corresponding **thigh and calf source images**.
- Measure each PNG's alpha-weighted *per-row centre line*, smooth over seven nearby rows, then sample the **original premultiplied RGBA texture horizontally** at a small row-dependent scale. This preserves original shading, freckles and transparency rather than filling gaps with uniform skin colour.
- Keep the width multiplier between **0.955 and 1.055**. Thigh contour slightly widens near the top and narrows near the knee; calf subtly follows upper-calf volume and tapers toward the ankle.
- No change for knee/hip bends under 5°. Blend in with a smooth curve over roughly the next 37° and quantize into eight cached variants per sprite. Original PNG images are never replaced or overwritten.
- The new add-on transparently wraps the already enabled `drawTexturedLimb` routine; while a derived PNG is decoding it renders the original source. The module can be disabled instantly with `ZoeV510ContourTaperSetEnabled(false)`.
- Neutral standing stays **pixel-identical**. Entire face/hair/torso source layers are excluded from deformation. Four original source images and their independent derived variants remain separable.

## Local Chromium result
A real Chromium rendering test in the original embedded 700×1000 source preview (same poses, source image data, triangle limb warping enabled) found:

| Controlled pose | Pixels different on final canvas | Different facial pixels (y<400) | Standing unchanged? |
|---|---:|---:|---|
| Neutral (0°,0°,0°,0°) | **0** | 0 | Yes |
| Walk-like asymmetry (+24°/−21° hips, +30°/−22° knees) | **19,895** | 0 | Not applicable |
| Deep bend (+38°/−35° hips, +49°/−46° knees) | **26,167** | 0 | Not applicable |

Some edge alpha is decreased when narrowing a contour—4,775 pixels in the walk-like pose and 5,128 in the deep bend. This is **expected** of an actual silhouette adjustment, unlike #411's destination-over-only gap fill, but it requires a later **joint-gap / toe-to-hip continuity review** before production. The result is a change in pixels, **not a scientifically validated improvement in natural anatomy**.

The local handoff ZIP includes four unmodified original thigh/calf PNGs, four editable 100%-bend contour variants, a neutral/walk/deep-render comparison, metrics JSON and the algorithm's source.

## Source integrity and release gates
Original canonical v5.10 HTML `SOURCE_SHA256` remains unchanged. Only after its verified source and the source-patched geometry stages from #406/#408 pass the image-stage integrity checks is the optional contour add-on loaded, after #411's independent underlays. Startup, fallback and voice/controller semantics must remain unchanged.

The Node unit test protects original neutral identity, four-limb scope, width bounds, invalid image rejection and original-art loader order. The Chromium test compares the exact same pose with this add-on disabled/enabled, checks >1,000 changed lower-body pixels in a bend, 0 facial changes, and 0 neutral-pose changes; caches are verified separately.

**Not yet qualified**: live walking-frame joint coverage, 3/4 and side view proportions, changing skin texture masks, detached seams under maximum IK, render performance under continuous movement, and Mac-native deployment.

## CI blocker
The GitHub Actions runs for parent PRs #406/#408/#411 failed at runner startup with zero steps recorded. The loader in #411 also contained a literal `\\n` inserted into JavaScript; this was fixed on the #411 branch and carried into this branch before adding the new module, and the source loader now parses. **Do not promote the new stack to `main` until GitHub Actions executes its test steps and passes, including real browser acceptance.**
