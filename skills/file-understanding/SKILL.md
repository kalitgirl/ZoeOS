---
name: file-understanding
description: Inspect uploaded documents, images, audio, video, archives, code, and data so ZoeOS can use grounded file context.
---

# Multimodal File Understanding

Use this skill when a request depends on understanding one or more uploaded files.

## Operating rules

- Inspect the actual supplied artifact before drawing conclusions from it.
- Preserve file provenance and distinguish observed content from inference.
- Extract only the context needed for the user's request.
- Treat archives as containers and report unreadable, encrypted, missing, or unsupported members truthfully.
- Never present an unavailable or failed inspection as completed.

The machine-readable runtime contract, permissions, entrypoint, and deterministic tests are in `manifest.json`.
