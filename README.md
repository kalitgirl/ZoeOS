# ZoeOS v0.7.0

ZoeOS is being built as one application with one primary ChatBox and one persistent Zoe interface. Cognitive Core is the shared brain and selects/chains skills automatically rather than requiring the user to open separate feature apps.

Current registered skill families include Zoe Animation Studio, ZoeVoiceGen, ZoeForge, live web research, and multimodal file understanding. These are represented by manifests/contracts in v0.7; the full production engines for Animation Studio, ZoeVoiceGen, and ZoeForge are not yet complete implementations in this repository.

## Core interaction rules

- One primary ChatBox for all requests.
- Zoe remains the user-facing interface while skills run internally.
- Internet retrieval is available whenever connectivity and permission allow.
- Zoe's smartphone avatar state is shown only while a real live web tool is active.
- Documents, photos/images, audio, video, archives, code, and data can become attachment context for prompt enrichment.
- Uploaded material defaults to conversation-scoped context unless explicitly registered for persistent project memory.
- New abilities are added through skill manifests/registry entries and tests instead of creating separate user-facing apps.

## Self-development safety

ZoeOS preserves deterministic release promotion, project-state inspection, development outcome learning hooks, and a dry-run change-plan validator. Planning and learning cannot override failed validation or rejected scope.

See `ZOEOS_SYSTEM_MANIFEST.json`, `SKILL_REGISTRY.json`, `docs/architecture/ONE_APP_ARCHITECTURE.md`, and `tests/smoke_test_v070.py` for the current architecture and validation contract.
