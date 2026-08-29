---
name: web-research
description: Retrieve current web evidence for ZoeOS requests that require fresh, source-aware information.
---

# Live Web Research

Use this skill when the answer depends on current or externally verifiable information.

## Operating rules

- Preflight network availability and permission before retrieval.
- Prefer primary or authoritative sources and keep claims traceable to evidence.
- Separate sourced facts from inference and preserve relevant publication or event dates.
- Do not reuse stale cached material as though it were a live result.
- Never trigger a search animation or claim research succeeded until a real retrieval has started and returned evidence.

The machine-readable runtime contract, permissions, entrypoint, and deterministic tests are in `manifest.json`.
