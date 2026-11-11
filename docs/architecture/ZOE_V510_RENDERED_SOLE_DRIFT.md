# Zoe v5.10 — actual rendered-foot pixel audit

This diagnostic is stacked on PR #402 (projected sole-proxy calibration), which in turn is stacked on PR #400 (contact-driven root correction). It does not introduce a new production avatar, source art or voice model.

## What is measured

The primary v5.10 iframe is a **700×1000 embedded RGBA canvas**. The browser audit drives ZoeOS's actual `ZoeMotionRig.moveToPoint()` through four alternating walking goals instead of generating arbitrary angle-only walking. At roughly 80ms intervals the audit reads the source rig's eight currently applied joints, selected support foot, raw forward-kinematic ankle, projected sole proxy and bounded root translation, then samples **actual composited canvas pixels** near the predicted sole.

The pixel probe takes a 76×63-pixel ROI and finds the centroid of the lowest 7-pixel band of opaque artwork. It requires enough visible pixels, avoids clipped sampling windows, and rejects samples where the lower visible band is over 32px away from the art-derived proxy. Lost-tracked feet are recorded as failures, not zero drift.

The browser converts the accepted centroid to **CSS screen coordinates** using the actual iframe bounding rectangle. Within uninterrupted planted-foot runs it records maximal observed screen displacement, and counts successful frames, lost frames, gait phase wraps and support windows. All raw measurements and a browser screenshot are uploaded as a short-lived CI artifact.

## Why this is distinct from prior tests

Previously the source rig's `ZoeV510FootLockMetrics.residualPx` measured discrepancy between an **estimated** sole proxy and the projected world target; it did not inspect visible pixels. A real Chromium test on the original, SHA-pinned 700×1000 embedded source validated that the neutral-pose foot edge can be located from alpha pixels. The same test exposed ambiguity under some extreme angles (the lower band can move away or disappear from the ROI), so the probe explicitly reports confidence and lost-track frames.

This method is **diagnostic**, not a new acceptance threshold. The lower opaque band can contain pixels from an overlapping second limb, especially as legs cross, and is not a manually annotated anatomical sole. A high tracked-frame fraction, multiple gait wraps and support-run count are necessary before the reported drift can be considered representative. `measurementReady=false` is a blocker, not a pass.

## How to inspect in CI

After PR checks complete, open the **Zoe v5.10 primary artwork and visual migration** workflow and download the `zoe-v510-visible-sole-drift` artifact. It includes `visible-sole-drift.json` and `movement-evidence.png`. Run locally against the same ZoeOS browser harness:

```sh
npm ci --prefix tests/browser --no-audit --no-fund
npx --prefix tests/browser playwright install chromium
python tests/browser/serve.py
# From another terminal:
node tests/browser/zoe-v510-visible-sole.browser.cjs
```

## What remains before calling foot locking finished

1. Compare matched walking routes **with and without** compensation, and verify real screenshot improvement rather than only proxy residual improvement.
2. Inspect recorded lost-track cases frame-by-frame, especially ankle gaps and crossed legs.
3. Add explicit limits on real pixel drift and failures **after** establishing a reliable labelled-foot detector.
4. Validate turning, speed changes, transitions, small-device scaling and voice/motion concurrency.
5. Confirm no duplicate avatars and retain the old painted renderer only for missing-artwork recovery.

The source artwork SHA-256 and the canonical Zoe identity remain unchanged. This audit runs in CI and does not deploy anything to the user's Mac.
