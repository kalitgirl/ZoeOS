---
name: animation
description: Route ZoeOS animation, character-motion, lip-sync, and rendering work through the available local animation backends.
---

# Zoe Animation

Use this skill for animation, character motion, lip-sync, or video-rendering requests made through the single ZoeOS ChatBox.

## Operating rules

- Preserve Zoe's canonical identity and persistent on-screen presence.
- Select a backend only after checking its hardware and model readiness.
- Prefer the current local backends declared in `manifest.json`; treat legacy backends as compatibility paths only.
- Do not claim a render succeeded unless the backend produced and validated the requested artifact.
- Keep imported media unchanged unless the requested workflow explicitly calls for an edit.

The machine-readable runtime contract, permissions, entrypoint, and deterministic tests are in `manifest.json`.
