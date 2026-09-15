# Avatar image repair for the supplied ZoeOS v0.32.0 source

## Current integration verification — 2026-09-16

The repair was applied to GitHub main `ceebf79ce7776b3c8f404af9a915140979b65542`
in an isolated checkout. No backend, provider configuration, runtime data or
other native project was replaced. Two additional CSS fixes preserve `hidden`
workspaces and keep the fixed chat bar inside the viewport and above the avatar.

Local verified: 148 `smoke_test_v*.py` scripts, 17 skill-layout unit tests,
12 avatar-startup Node tests, 2 complete image-decoding tests, 6 document/layout
tests, 10 canonical/presence checks, JavaScript syntax and Python compilation
passed. The chat/audio handoff smoke check passed. The repository's macOS Xcode
scheme built successfully in Debug with signing disabled (arm64 and x86_64).
This is a compile check, not a signed/device distribution or native runtime test.

The real desktop browser loaded the restored avatar and allowed Dashboard to
Settings navigation. The unexpected workspace overlay and off-screen chat bar
were reproduced and corrected. The original peach image background remains;
this is not new transparent artwork or a natural walking/lip-sync implementation.

The separate `ZoeOS_Painted_Room_v0.4.2_Fluid_Turns_Candidate.zip` was downloaded
and evaluated but is deliberately excluded from this repair: its 1000x640 room
projection makes the character too small in the narrow neon dashboard stage.
Automated movement tests passing did not establish visual suitability. Its
layout and browser acceptance must be reconciled before a separate integration.

The remaining sections record the source archive's earlier validation, not
additional tests performed by this integration. GitHub merge status is recorded
by the associated pull request rather than asserted in this document.

This repair is based on `ZoeOS-main(1).zip`. It preserves the supplied v0.32.0
backend and repairs the existing neon dashboard. It has not been pushed or
merged into GitHub, and the remote repository revision was not verified.

## What failed

- `zoeos_ui/assets/zoe_body.svg` existed, but its embedded WebP was malformed:
  invalid base64 padding and image bytes that failed decoding. Checking that
  the SVG file existed was insufficient.
- The macOS preview also contained malformed JPEG base64.
- The dashboard included duplicated document/layout markup, eleven duplicate
  IDs, two ChatBoxes, and duplicate app/rig scripts.
- The renderer hid the static image without verifying texture upload and the
  first draw, and did not restore it after WebGL context loss.
- Neon and compact layout rules could crop a full-body avatar.

## Changes

Both image consumers now embed the intact, existing full-body reference
`skills/zoeforge/jobs/zoe-nautical-v1/views/01_front.jpeg` (932 × 1536).
Its SHA-256 is
`d1076c61604b34569101d3a3361c3075007e455a5da9e033edd5b62aa89f2da1`.
The source JPEG pixels and proportions are preserved. Its peach background is
also retained; this repair does not create a transparent cutout or a new model.

The dashboard has one document, one primary ChatBox, and one instance of each
script. Voice attachments, cognitive status, ZoeCode, and persistent presence
remain connected. Runtime cards are grouped below the neon cards.

WebGL startup keeps the static avatar visible until the first successful draw.
Image/upload/draw failures and context loss restore static fallback. Duplicate
rig injection cannot create a second animation loop on the same canvas.

The avatar is smaller and stays within the stage at supported anchors. Compact
presence overrides conflicting mobile stage sizes. Desktop content can scroll
to the runtime cards. These CSS changes have not been visually tested in a browser.

## Validation performed

- 2 full image-decoding tests: the web and native payloads match the original JPEG.
- 5 document tests: single shell, unique IDs/scripts, retained app features.
- 12 renderer tests using a mocked WebGL context: successful startup, cached
  image ordering, duplicate loading, failed image/upload/draw and context loss.
- 10 existing canonical asset and persistent-presence checks.
- Existing v0.8.1 avatar, v0.8.2 mesh, and v0.10 neon dashboard smoke scripts.
- Local HTTP checks: dashboard, all 16 linked assets, served image decode,
  and health response reporting v0.32.0.

The new tests reject the corrupted image and duplicate-startup/document cases
in the original archive. CI now runs the new decoding and startup tests.
Pillow is a test-only dependency, not a runtime requirement.

Browser screenshots, WebKit rendering, macOS compilation and GitHub CI were
not run here. This is a missing-image repair to the supplied source, not the
separate painted-room locomotion candidate from earlier work.

## Use the repair

The accompanying download includes the repaired source tree and a patch for
the exact supplied archive. Keep your existing configuration and runtime data.
Restart ZoeOS from the repaired source. Rebuild the macOS app if using its
embedded Preview Zoe sheet; replacing server files alone cannot update an
already-built native preview.

For an existing checkout of the same source, check and apply the included patch
from the repository root:

```sh
git apply --check /path/to/ZoeOS_v0.32.0_Avatar_Image_Repair.patch
git apply /path/to/ZoeOS_v0.32.0_Avatar_Image_Repair.patch
```

If the checkout has moved ahead, review and reconcile the patch rather than
overwriting newer files with the complete source archive.
