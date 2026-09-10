# ZoeVoiceGen module inside ZoeOS

This directory is the canonical in-repository home for ZoeVoiceGen releases used by ZoeOS.

## Layout

- `CURRENT.json` selects the active release and pins its SHA-256.
- `releases/vX.Y/` contains an immutable ZoeVoiceGen source release, stored as base64 package parts so the GitHub connector can preserve the complete archive without spreading ZoeVoiceGen code through ZoeOS core folders.
- `skills/voicegen/runner.py` is the thin ZoeOS bridge. It verifies, reconstructs and extracts the selected release into `.zoeos_runtime/voicegen/modules/<version>/` before executing its backend.

## Updating ZoeVoiceGen

1. Add a new immutable folder such as `releases/v1.4/`.
2. Add the complete release package parts and checksum.
3. Test it without changing older release folders.
4. Change only `CURRENT.json` to promote the new version.
5. Roll back by pointing `CURRENT.json` back to the prior version.

Do not copy ZoeVoiceGen implementation files into `zoeos_ui/`, `zoeos_integration/`, or `skills/voicegen/`. Those areas should contain only ZoeOS integration/bridge code.

## Voice Studio M1

`studio/` contains the profile, dataset, local training, validation, portable
voice-package, and Studio UI implementation. Its small ZoeOS adapter is
`skills/voicegen/studio.py`; the existing command bridge is
`skills/voicegen/module_runner.py`. Open **Voice Studio** in the existing ZoeOS
shell. See `studio/README.md` for usage, verification, and engineering-quality
limits. The engine stays at v1.3 and no newer ZoeOS core version is replaced.
