# Zoe v5.10 world-foot target coordinate adapter (not active)

The current ZoeOS gait engine preserves physical contact points in room-world coordinates `pose.left.world` and `pose.right.world`. The first v5.10 primary-avatar foot lock uses only contact flags and a bounded, canvas-local root correction. This code is the **next input contract** toward genuinely keeping a planted sole in the same on-screen location while Zoe walks.

The `ZoeV510FootTargets.toCanvas()` helper projects the grounded world point through the current room camera (`ZoeCharacter.project`, `presence.layout.{ox,oy,fit}`) and through the parent iframe position and scale. It produces finite bounded coordinates in the native 700×1000 v5.10 canvas. Input validation ensures incomplete or offscreen coordinates cannot accidentally move the main avatar. The `targets()` helper exposes only two target coordinates and contact flags—never private room snapshots, voice, chat or other application state.

**This PR does not activate the adapter**, modify the production renderer, or replace the current PR #400 contact-lock behavior. It is a tested prerequisite for the future integration, which must track the actual rendered sole placement, handle camera motion and double-support transitions, and clamp all corrections against verified visual measurements.

Tests exercise coordinate mapping, camera + frame translation invariance, incomplete input rejection, invalid projections and safety bounds. A future implementation must attach this adapter to the parent main-avatar controller, synchronize targets with the sandboxed renderer protocol, instrument visible foot drift over at least two gait cycles and preserve fallback to the painted renderer.

The new helper is not a native Live2D foot IK solution and makes no such claim.
