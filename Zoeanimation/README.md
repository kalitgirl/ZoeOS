# Zoeanimation

`Zoeanimation/` is the update boundary for Zoe Animation Studio inside ZoeOS.

## Purpose

Animation backends, compatibility policy, adapter notes, model/update metadata, and animation-specific changelogs live here so routine Zoe Animation Studio updates do not require edits to ZoeOS core orchestration code.

ZoeOS keeps a small stable bridge in `zoe_animation/` and the registered skill manifest in `skills/animation/manifest.json`. Those bridge files should change only when the interface contract itself changes.

## Layout

- `config/upstreams.json` — current upstream repositories, tested/recommended versions, dependency constraints, UK/personal-use compatibility flags, and explicit exclusions.
- `adapters/` — adapter-specific implementation notes and, as executors are added, their self-contained code/configuration.
- `updates/CHANGELOG.md` — chronological Zoe Animation Studio update record.
- `UPDATE_INDEX.json` — machine-readable pointer to the current animation module state.

## Update rule

For an ordinary generator/model/version refresh, update files under `Zoeanimation/` first. Avoid touching ZoeOS core unless a stable interface has to change.

Third-party code and model weights are not vendored into this folder by default. Adapters should use official upstream repositories/downloads externally and record compatibility here.
