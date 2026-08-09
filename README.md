# ZoeOS v0.8.0

ZoeOS is one application with one primary ChatBox and one persistent Zoe avatar. Cognitive Core selects and chains internal skills so the user asks Zoe what to do without switching between separate applications.

Current registered skill families include Zoe Animation Studio, ZoeVoiceGen, ZoeForge, Live Web Research, and Multimodal File Understanding.

## v0.8 Skill Extensibility

New Zoe abilities are discovered from validated manifests under `skills/`. Adding a valid skill no longer requires editing the central registry.

Every skill must preserve the single-ChatBox interface, declare its inputs, outputs, permissions, internet requirements and tests, and pass manifest validation before ZoeOS registers it.

See `SKILL_MANIFEST_SCHEMA.json` and `skills/README.md`.
