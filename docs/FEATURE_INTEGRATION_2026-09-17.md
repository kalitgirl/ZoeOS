# ZoeOS feature reconciliation — 17 September 2026

Base: `ae67a0f5b3874b3ad54ab90be3b074458e2373e7` (`main`, p8), reconciled with
`1f4eda24fd092888a7af0b8ba337139023ba03da` (SurfaceCorrect PR #324).

## Integrated in this change

- Painted-room v0.4.2 from the supplied fluid-turns candidate: directional views,
  foot-contact gait, acceleration/deceleration, interaction attention, pause,
  reduced motion, viewport docking and legacy image/WebGL fallback. The current
  neon dashboard, primary ChatBox, audio attachments and ZoeCode controls remain.
- A full-width desktop movement stage, readable phone-scale artwork, one source
  of truth for render/hitbox size, visible movement controls and no avatar HUD.
- ZoeSurfaceCorrect v0.1.0 from the uploaded patch, also verified against the
  `codex/integrate-surfacecorrect-v0.1.0` service blob `69e0bd0`: owner-gated
  plan/verify/correct requests and report/image downloads in the primary ChatBox.
- Project-state scanner fixes: no-follow descriptor traversal, bounded streaming
  reads/enumeration/depth, required snapshot identities, Windows path rejection,
  worktree metadata exclusion, escaped byte filenames and post-scan stable
  binding verification. Unsupported no-follow platforms fail closed.
- Runtime CI now also runs on `main`; scanner regressions and real-browser
  desktop/phone Chromium/WebKit acceptance run in CI.
- Native macOS owner-session bootstrap: private child port, strict health
  identity, bounded private stdout parsing, in-memory WebKit cookie setup,
  redirect-safe page loading and child termination on app quit. A native build
  workflow and protocol/real-server regressions cover the handoff.

## Preserved, not re-merged from stale branches

Canonical image repair (#317), enhanced model client, voice-studio sources,
Zoeanimation preflight and p6–p8 maintenance work are already present in main.
Older branch names often refer to code since squashed or superseded. Merging
them wholesale would regress current files. PR #318 is an older p6 variant of
the p8 project-state feature and must not overwrite current release evidence.

Historical release JSON/checksums are unchanged. Explicitly superseded source
bytes are retained in `releases/source-baselines/`; historical hash tests check
those exact bytes, while current code is exercised independently.

## Local verified

- 154 regression smoke scripts pass on macOS with provider keys blanked.
- SurfaceCorrect: 14 tests pass, including owner authorization, final pixel
  protection, verification, failed receipts and report cleanup. Inpainting uses
  a test backend; these are not real-model quality results.
- Project-state hardening: 9 passed, 1 APFS filename case skipped after its
  serialization assertion passed; Linux CI exercises that filename case.
- Existing p8 project-state tests: 16 pass.
- Avatar/gait/fallback Node suite: 69 pass, including responsive draw scale.
- DOM structure: 6 pass. Manual in-app-browser desktop and 390×844 previews show
  artwork and working movement controls; no console errors observed in that check.

- macOS SwiftUI shell: Xcode Debug build passed with signing disabled. This is
  the repository's macOS target, not a device test or the older standalone iOS app.
- Voice Studio: 75 tests pass; animation preflight: 35 tests pass. These exercise
  contracts and readiness, not installed model inference or production voice quality.
- Native bootstrap protocol: 18 Swift assertions pass. A real port-zero server
  test verifies the owner-cookie redirect and protected-route access.

## GitHub verified during integration

At `df71a2b`, runtime validation, source snapshot and SurfaceCorrect workflows
passed. The browser run passed 18 applicable cases and failed two mobile scroll
setups: returning to the heading no longer hides the newly full-width room.
The revised test scrolls past the room and asserts that it is off-screen before
checking compact placement. Its rerun and the native changes require fresh CI.

Exact-head GitHub checks must be checked before merge; local checks above do not
assert that remote CI passed.

## Not claimed complete

The atlas is generated reference-derived artwork, awaiting Kaliya's likeness
acceptance. Side art is mirrored, turns are blended painted views, and motion
quality remains a visual acceptance task; no real 3D skeletal asset is installed.
Physical iPhone, keyboard/audio hardware and production voice likeness have not
been validated. Model/voice/animation backends still need their own healthy
configuration and weights. Several dashboard cards are design demonstrations,
not connected calendar, music or task services. These limitations must remain
visible rather than being represented as completed integrations.
