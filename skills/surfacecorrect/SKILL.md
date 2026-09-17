---
name: surfacecorrect
description: Plan, verify, and correct explicitly marked tattoo regions using the existing local ImageGen pipeline.
---

# ZoeSurfaceCorrect

Use this skill for tattoo-reference verification and bounded tattoo correction.
It runs inside ZoeOS's main ChatBox and reuses `skills/imagegen`; it is not an
independent application or a replacement image-generation engine.

- Require a real source image, cropped tattoo reference, and explicit pixel
  bounding box. Never infer, add, relocate, or mirror a tattoo.
- Plan by default. Correction requires `action: correct` and `execute: true`.
- Preserve identity/style references, bounded retries, and deterministic seeds.
- Preserve original pixels outside the explicitly marked regions and verify
  every target against the final output before publishing a corrected image.
- Report structural similarity as a heuristic, never proof of exact matching.
- Fail on missing models, invalid inputs, failed verification, and failed saves.
- Keep the existing perspective alignment. Full cylindrical surface unwrapping
  is not implemented and must not be claimed.

See `README.md` for the ChatBox, HTTP, and Python request contracts.
