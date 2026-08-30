# ZoeOS v0.30.4

- Binds versioned-skill compatibility evidence directly into `SelfBuildReadiness` when the current inspection contract declares that control.
- Binds version-pin drift evidence into the same readiness packet, so stale exact historical pins and parse blockers now stop self-change preflight rather than living only in orchestration prose.
- Preserves legacy generic readiness fixtures and workspaces that do not declare versioned-skill controls.
- Keeps compatibility and drift evidence deterministic, advisory-only, and unable to execute commands or mutate repositories.
- Updates self-development orchestration to v1.6, self-inspection to v0.37.0, readiness policy/manifest to v0.30.4, and the ZoeOS system manifest to v0.30.4.
- Preserves ZoeVoiceGen v1.3, ChatBox audio handoff, prior compatibility/drift gates, Cognitive Core learning/preflight controls, Evolution, ZoeForge, Animation, ImageGen, canonical avatar, and UI contracts.
