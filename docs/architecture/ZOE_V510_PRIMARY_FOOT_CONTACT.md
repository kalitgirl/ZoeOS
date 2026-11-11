# Zoe v5.10 primary avatar — stance-controlled root compensation

## Scope

ZoeOS v5.10 is already the default visual, with its original verified 17-sprite artwork in `character/source_art/zoe-v510`. The old painted avatar remains recovery-only. This increment addresses a real missing connection: the v5.10 HTML already implements `footForwardKinematics`, `footLockAnchor` and `appliedRootOffset`, but the primary controller previously sent **only eight joint angles**, so the root compensation was never controlled by ZoeOS's authoritative stance flags.

## Changes

1. Load the original `zoe-v510-primary.html` bytes through the existing SHA-256 verification. Build an **in-memory sandboxed** `srcdoc` including a reviewed `/web/zoe-v510-foot-lock.js` script. The GitHub-owned original artwork file and published SHA-256 remain **unchanged**.
2. Send only the left/right `contact` booleans calculated by `ZoeGaitPose` alongside the original eight joint values. Do not transmit room-world foot positions, voice or user data.
3. Inside the frame, authenticate the sender as the parent window, match the session token and reject non-finite or incomplete joint poses. The script waits until the existing v5.10 pose receiver has actually applied the angles.
4. Keep the current planted support foot if both feet are in contact; transfer the root anchor only on support change. Preserve the previous bounded root compensation on transfer to avoid one-frame jumps. Disable the anchor when neither foot contacts the ground.
5. Restrict root correction to **36 canvas pixels**; do not allow unbounded whole-body translation. Existing avatar loading, mode detection, hit targeting and fallback remain active.

## Limits and release verification

This is **local 2D root compensation**, not full world-space sole locking. The main avatar moves across the screen with ZoeOS's room motion controller, and a relative root offset does not cancel that screen-space motion. Also, the source's 2D bone masks may still show ankle/knee seam gaps at extreme angles. No native Cubism MOC3 was created.

Acceptance tests cover the support transitions, motion-input validation, bounded correction, original-art SHA protection, browser primary startup, and missing-art fallback. The new adapter does not require modifying the large embedded 17-sprite primary asset.

Follow-on work: drive two-bone IK from projected world-foot anchors and benchmark visible sole displacement over walking, stopping, turning and recovery. Visual acceptance remains required before claiming anatomical quality is finished.
