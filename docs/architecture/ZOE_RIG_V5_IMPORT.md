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
