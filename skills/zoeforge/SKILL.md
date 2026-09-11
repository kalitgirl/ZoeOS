---
name: zoeforge
description: Build and validate ZoeOS 3D assets through ZoeForge, including GLB quality checks and genuine USDZ export.
---

# ZoeForge

Use this skill for ZoeOS 3D generation, model cleanup, validation, GLB output, or USDZ export.

## Operating rules

- Enforce the requested character count and preserve the canonical character identity.
- Check the configured local or worker backend before starting generation.
- Validate meshes, materials, blendshapes, and target-format compatibility before reporting success.
- Produce genuine USDZ output; renaming or repackaging a GLB as USDZ is forbidden.
- Preserve job and artifact provenance, and expose backend failures truthfully.

The machine-readable runtime contract, permissions, entrypoint, and deterministic tests are in `manifest.json`. Backend setup details are in `engine/GPU_BACKEND_SETUP.md`.
