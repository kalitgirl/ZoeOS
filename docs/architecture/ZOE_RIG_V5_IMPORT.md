# Zoe Rig v5.00.00 — isolated review import

The original checkpoint (SHA-256 `92e7895d87ef4fc0952f3c709e663df7d7ef502393e0489150315a609c31ccf5`) is a **standalone HTML canvas walking review**, *not* a production Live2D Cubism export. It contains embedded sprite artwork, experimental torso/limb deformation, two-bone leg IK, knee branch controls, foot-contact diagnostics, and a neutral/stride image smoke test. The embedded predecessor source is v3.70.00.

To stage the original supplied ZIP into a checkout of ZoeOS:

```sh
python scripts/import_zoe_rig_v5.py /path/to/Zoe_Rig_v5.00.00_Walking_Review_Checkpoint.zip
python -m zoeos_ui.server
```

Open http://127.0.0.1:8765/web/zoe-rig-v5-review.html to inspect the sandboxed experimental preview. Running the preview's rendering smoke test **does not certify** visual alignment, natural gait or contact stability. Review the browser console and sample all walking poses before any activation work. If the iframe's opaque origin prevents canvas readback, use a separate, isolated browser context for the authoring smoke test rather than granting the embedded preview same-origin privileges.

The original checkpoint contains a confirmed JavaScript bug: `adaptiveJointFactor` references an unbound `angles` variable. The checksum-pinned importer repairs exactly that expression to `vals` after validating the original full archive and HTML SHA-256. The original ZIP remains unchanged. In a local Chromium review of the repaired preview, all 17 embedded images decoded, neutral/stride canvases rendered, and the pose-difference smoke test passed with no console errors. This is a technical smoke test, not approval of gait, anatomy, or likeness.

The existing persistent painted avatar, its fallbacks, voice controller, semantic ZoeMotionRig contract and canonical identity are untouched. This checkpoint cannot be passed to ZoeLive2DPackage.importPackage: that requires a real validated .model3.json, .moc3, textures and provenance/binding manifests that are **not** in the v5 checkpoint. To make v5 the default character, an independently authored integrated runtime and visual acceptance tests are still needed. No release or live deployment is claimed.

The original v5 checkpoint ZIP is not committed by this PR. It is retained in the owner's ChatGPT Library and is an optional local input to the importer. The separately delivered ZoeOS import package already includes the extracted preview, embedded predecessor ZIP, manifest and source README. An isolated review PR alone does not install the preview on a running machine.

## Experimental ZoeOS motion bridge (opt-in, v5.00.00)

The v5 staging importer now inserts a parent-only, numeric `postMessage` receiver into the **verified original** HTML checkpoint after its existing one-identifier repair. Any changed or unexpected source HTML is rejected by the checksum gate. Re-run the importer with the original v5 checkpoint archive to install this version of the preview; older staged HTML does not contain the receiver.

With the regular ZoeOS interface open in one browser tab, go to **Settings → Live2D authoring → Open walking and gesture comparison** (or `/web/zoe-rig-v5-review.html`) in another tab. Click **Connect to running ZoeOS**. Both tabs must be from the **same ZoeOS origin** for `BroadcastChannel` to connect. The preview requires a staged local `manifest.json` with `review_bridge_preview_sha256`; if it is absent, connecting is refused and the manual pose controls remain available.

The main ZoeOS page responds only to requested motion snapshots. Only clock, moving state, speed, a small gesture allowlist and bounded arm-swing values are transmitted. **Chat messages, goals, user files, source art, cognitive state and voice data are not transmitted.** The review page maps this state to eight v5 joint angles and sends them into the sandboxed iframe; only messages from its parent window with a complete finite, in-range joint pose are accepted. The default ZoeOS renderer is never changed.

The bridge maps movement into an approximate *review pose*; it is not a direct skeletal retargeting system or proof of stable foot planting, precise contact physics, head turning, gaze, lip sync, outfit physics, or production readiness. The original v5 movement, manual controls, and smoke-test button remain available with the bridge disconnected. The user's 17 layered PNGs and atlas remain **separately delivered**, not GitHub-committed production avatar assets.

Regression checks:
```sh
python -m unittest discover -s tests -p 'test_zoe_rig_v5_import.py' -v
node --test tests/zoe_v5_motion_bridge.test.cjs
```
