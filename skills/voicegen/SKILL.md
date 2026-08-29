---
name: voicegen
description: Run ZoeVoiceGen voice isolation, target-speaker/singer extraction, voice conversion, native TTS, and authorised short-reference Quick Clone workflows.
---

# ZoeVoiceGen

Use this skill for ZoeOS voice isolation, target-speaker/singer extraction, voice conversion, native Zoe TTS, singing workflows, or authorised Quick Clone TTS.

## Operating rules

- Keep voice isolation as preprocessing for both training and conversion inputs.
- Validate every reference before use and require explicit authorisation for Quick Clone mode.
- Prefer native Zoe TTS for Zoe's avatar speech; label browser speech synthesis only as fallback.
- Preserve provenance and optional synthetic-audio marking settings.
- Use target-speaker/singer extraction only when ZoeVoiceGen reports that operation ready.
- Never report generated audio or a trained voice model unless the configured backend produced and validated it.
- Keep ZoeVoiceGen implementation releases under `modules/ZoeVoiceGen/releases/`; keep this skill package as a thin ZoeOS integration layer.
- The primary ChatBox may stage up to two conversation-scoped audio attachments: source first, optional target/reference voice second. Chunk staging must stay local, hash the completed file, and delete the temporary staged input after the ZoeVoiceGen job finishes or fails.

The machine-readable runtime contract, permissions, entrypoint, and deterministic tests are in `manifest.json`.
