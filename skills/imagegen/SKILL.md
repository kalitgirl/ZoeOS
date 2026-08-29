---
name: imagegen
description: Generate or precisely edit images with ZoeOS local-first models, reference locks, quality checks, and bounded self-repair.
---

# Zoe ImageGen

Use this skill for ZoeOS image generation, reference-conditioned edits, inpainting, outpainting, variations, or image-quality repair.

## Operating rules

- Preserve locked identities, requested composition, and supplied reference roles.
- Use masks precisely: white regions regenerate and black regions remain protected.
- Keep repair attempts bounded and reject candidates that degrade verified quality.
- Require a real reference and target region for tattoo-detail work; never invent or relocate tattoos.
- Do not claim model readiness, exact tattoo matching, benchmark acceptance, or successful generation without the corresponding local evidence.
- Keep hosted adapters optional; the default architecture remains local-first and offline-capable.

The detailed capability contract, model profiles, permissions, entrypoint, and deterministic tests are in `manifest.json`.
