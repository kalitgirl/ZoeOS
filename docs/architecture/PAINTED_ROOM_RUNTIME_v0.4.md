# Painted room runtime v0.4.2 integration candidate

This candidate connects ZoeOS semantic avatar events to a full-stage painted
2D renderer with a viewport presence host. It does not claim consciousness, motion-capture quality, a
recovered 3D model, or browser/device certification.

## Runtime ownership

- `app.js` remains the authority for chat, speech, gesture and real-web phone
  cues.
- `integrated-rig.js` owns one requestAnimationFrame loop and one viewport
  canvas, keeping the same renderer across room and compact layouts.
- `presence-layout.js` computes viewport placement and room/compact selection.
  It reserves space for visible chat/navigation bars and adds return hysteresis.
- `room-motion.js` owns normalized room position, acceleration, braking,
  heading and destination completion.
- `gait-pose.js` advances steps from actual root displacement and keeps planted
  feet fixed in world space.
- `character-renderer.js` paints the generated directional turnaround atlas as
  a deforming full-body mesh. It is 2D artwork with depth projection, not 3D.
- Its directional blend retains all current artwork weights when retargeted.
  A small heading hysteresis prevents boundary chatter; exponential damping
  follows simulation time at different frame rates. Resize redraws at the same
  time preserve the blend. Reduced motion selects a single direction immediately.
  `renderer.snapshot().facing` reports detached weights for the four views.
- The historical WebGL front-view rig remains available when the integrated
  renderer cannot initialize; the canonical SVG is the static fallback.

## Integrated behaviour

- Existing left, centre, right and workspace navigation calls use room-space
  destinations.
- Zoe may wander after an idle interval, but stops choosing ambient travel
  while the user is interacting, speech/listening is active, the phone cue is
  visible, reduced motion is requested, or another route is active.
- Interaction focus, pending chat, queued/active speech, microphone listening
  and the semantic speaking/listening classes independently hold viewer
  attention. Its rising edge cancels the current journey with controlled
  braking; the idle heading then turns towards the viewer. Dropping one source
  cannot release another source's hold. Explicit destinations submitted during
  an interaction are latest-only and begin after the last hold ends.
- Gait selection includes stroll, walk, brisk walk, tiptoe, run and skip. The
  sequence is bounded and mood/energy filtered; it is not frame-level noise.
- A double-click on clear stage space requests a destination. The planner
  clamps it to the safe room footprint.
- A tap is not a walk command. Dragging starts after six screen pixels and
  preserves the difference between the grab point and Zoe's feet. Pointer
  cancellation releases the drag attention hold without dispatching a trip.

## Lifecycle and completion contract

The canvas, avatar and speech bubble are reparented once to `zoePresence`, outside
the stage's clipping and grid stacking contexts. The transparent host ignores
pointer input except at the avatar and speech. Its stacking
level remains below the ChatBox and mobile navigation. Original parents/siblings
are restored before the legacy fallback is started.

When the projected body no longer fits in the usable visual viewport, a workspace
is open, or the stage is too narrow, the character uses compact framing. Room
travel waits at the exact existing coordinate; the same gait engine settles
the feet and the presentation heading turns toward the viewer. Returning to room
framing resumes the route. This is separate from user attention, which still
cancels an interrupted trip. Compact placement suppresses ambient destinations.
Latest explicit queued destinations replace older ones and wait for room framing.

`snapshot().presence` exposes the mode, reason, safe rectangle, frame and drawing
transform. `screenToRoom(clientX, clientY)` and `dragDestination(position, dx, dy)`
use that shared transform and return null in compact mode. App drag release is
discarded if the frame changed during the gesture. `avoidRect()` chooses the
compact edge with less overlap when a supported dialog or panel appears.
There are no user-facing Pause/Resume or Move aside controls; the controller's
programmatic suspension hook remains available for lifecycle integration and tests.

Stage/home/chat resize, captured document scroll, home view class changes and
visual viewport resize/scroll refresh placement. Canvas storage is resized only
when its viewport dimensions or pixel ratio change. Layout is refreshed even
while animation is paused or reduced, without creating another RAF. Bubbles use
bounded viewport coordinates and scroll long content. Compact framing reserves
no space for a movement-control bar.

`window.ZoeMotionRig.snapshot().phase` is `loading`, `ready`, `failed` or
`disposed`. `moveTo(name, {gait, pace})` and `moveToPoint({x, depth}, options)`
resolve `true` on arrival and `false` on replacement, interruption, rejection
or disposal. Invalid coordinates return `false` without replacing valid travel.
Loading retains one latest requested destination. Failures and a ten-second
artwork-load timeout settle queued promises and start the legacy fallback once.
Only a successful first painted draw reveals the new rig.

The integration uses one simulation clock for movement and gesture blending.
Visibility, manual pause and persisted page exits cancel the pending RAF;
resume resets its timestamp and schedules exactly one RAF. Non-persisted page
exits dispose the renderer and its observers/listeners. Reduced-motion changes
cancel travel and park feet/gesture offsets without replaying stale movement
when the preference is switched back. This lifecycle applies to the painted
controller; the historical WebGL fallback is not a newly certified renderer.

Public attention calls accept `setFaceViewer(boolean, sourceName)`; hosts must
release their own source. `setPaused(boolean)` holds/resumes the existing
journey. Pausing does not cancel audio, chat or external work.

UI journey revisions ignore obsolete completions and delayed status responses.
Speech revisions discard callbacks from canceled utterances. The existing
native-audio cancellation event releases only the speech hold. Partial local
gesture/movement status cannot clear an active research-phone cue; an explicit
prop update ends it. No fake research or new provider execution is introduced.

## Verification in this patch

- Node's built-in test runner executes the shipped controller and app with
  deterministic DOM, RAF, timer and speech doubles; navigation/motion/gait are
  the real shipped modules. Canvas drawing is stubbed in these lifecycle tests.
- Existing Python smoke scripts remain standalone assertion programs, not
  unittest-discovered test cases.
- `tests/http_test_painted_room.py` starts the actual local server and checks
  seventeen read-only routes, including the exact served atlas bytes. It neither
  launches a browser nor calls a model/voice provider.
- Browser pixel/performance testing, actual audio output and iPhone behavior
  still require an on-device check. No new visual-quality claim is made from
  controller tests alone.
- `tests/painted_room_facing.test.js` checks interrupted turns, heading boundaries,
  rear-angle wrapping, frame-rate equivalence, pause/resume timing and reduced
  motion. A recording canvas executes the renderer for its resize/retarget check;
  it does not provide real pixels or a visual acceptance result.

## Truthful limits

The turnaround is a generated reference asset recorded in
`zoe-turnaround.provenance.json`. It is not the original skeletal model. This
candidate has automated source/runtime tests and local HTTP checks; visual
browser and iPhone verification remain outstanding.
Native Canvas samples checked three placement envelopes independently of the
DOM. They do not validate browser CSS, keyboard behavior, focus, or compositing.
The app viewport host cannot guarantee visibility above browser top-layer dialogs
or unrelated fullscreen content. The historical fallback has its earlier layout.

## Next on-device check

1. Start `python -m zoeos_ui.server`, open the local shell and confirm the rig
   reports `painted-room-v0.4.2`, with the same full-body artwork.
2. Click left/right rapidly. Only the newest destination should finish; the
   label should not jump back to an old anchor.
3. While she is walking, focus the ChatBox. She should brake and turn towards
   you. Request a destination during speech: it should wait until both speech
   and input focus have ended.
4. Switch tabs and return. Look for a smooth continuation
   with no teleport, double-speed animation or frozen character.
5. Turn on the device's reduced-motion preference during a walk. Travel and
   gesture movement should stop. Turning it off must not replay the old trip.
6. Test portrait/landscape sizing, drag cancellation, microphone start/end and
   actual voice output. Record any clipping, poor pacing or audio mismatch.
7. Scroll Zoe out of the room and back. Check compact placement above chat,
   planted feet, and continuation of the saved destination. Open another
   workspace; confirm there are no Pause/Resume or Move aside buttons in the
   display or keyboard focus order. Supported dialogs should automatically move
   Zoe out of the way without blocking chat.
8. Open the phone keyboard and rotate/zoom the viewport. Check that Zoe and her
   speech stay visible. Try dragging while scrolling or resizing: release should
   not create a new destination from the old coordinates.

These are acceptance checks to perform, not a record of checks already passed.
