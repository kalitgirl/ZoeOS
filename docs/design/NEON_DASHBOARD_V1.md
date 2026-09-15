# ZoeOS Neon Dashboard V1

Status: approved integration direction
Date: 2026-08-09
Canonical character source: `character/ZoeOS_Character_Manifest_v1.0.json`

## Purpose

This design captures the approved ZoeOS dashboard direction supplied by Kaliya: a dark navy/black desktop shell with neon purple, violet and pink accents, glass-like cards, a persistent full-body Zoe character, compact utility cards, mood and wardrobe surfaces, music controls, notes, tasks and an always-available ChatBox.

The reference is a design target, not a screenshot to paste into the application. ZoeOS recreates the structure as live HTML/CSS/JS so the avatar runtime, accessibility hooks, skill routing and state APIs remain functional.

## Locked UI principles

- Zoe remains visibly present in the main UI and is never replaced by a generic assistant avatar.
- The canonical Zoe identity remains locked while emotion, pose, hairstyle, accessories and wardrobe state may change according to the character manifest.
- The main interaction surface remains one ChatBox. Dashboard controls can prefill or trigger that ChatBox but do not create competing assistant instances.
- Zoe may relocate, scale or use compact presence modes to avoid covering active UI.
- The visual language is dark, luminous and soft-edged rather than flat, white or corporate.
- Purple/pink neon accents should be used as focus and status light, not as a solid background wash.

## Dashboard composition

The integrated dashboard includes:

1. Left rail with ZoeOS branding, dashboard navigation and Zoe online state.
2. Dashboard heading and compact top controls.
3. Calendar card with next event.
4. Tasks card with progress.
5. System status card.
6. Persistent animated Zoe stage with speech bubble and gesture controls.
7. Music card with playback controls and waveform treatment.
8. Zoe's Notes card.
9. Chat-with-Zoe preview panel that routes conversation back to the single ChatBox.
10. Mood panel with selectable emotional states.
11. Wardrobe panel tied to canonical Zoe identity rather than replacement characters.
12. Quick actions and the persistent bottom ChatBox.

## Runtime integration

The visual shell continues to use `zoeos_ui/assets/zoe_body.svg`, the WebGL mesh deformation rig, `ZoeVisualRuntime`, `/api/avatar/event`, `/api/avatar/capabilities`, `/api/state` and `/api/chat`.

Dashboard-only behavior lives in `zoeos_ui/web/neon-dashboard.js`; visual overrides live in `zoeos_ui/web/neon-dashboard.css`. This keeps the new visual direction layered over the existing avatar/runtime contract rather than replacing it.

## Reference asset note

The originating reference image is the user-supplied concept titled `ZoeOS Neon Dashboard with Anime Assistant.png`. The repository integration intentionally reproduces it as executable UI instead of depending on the raster concept image at runtime.
