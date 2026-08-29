# Zoeanimation

`Zoeanimation/` is the isolated update boundary for **Zoe Animation Studio, a sub-skill of ZoeOS**.

It is not a standalone application, service, or separate product. ZoeOS remains the parent system, keeps the single primary ChatBox/user surface, and invokes Zoe Animation Studio through the registered animation skill contract.

## Purpose

Animation backends, compatibility policy, adapter notes, model/update metadata, and animation-specific changelogs live here so routine Zoe Animation Studio updates do not require edits to ZoeOS core orchestration code.

ZoeOS keeps a small stable bridge in `zoe_animation/` and the registered sub-skill manifest in `skills/animation/manifest.json`. Those bridge files should change only when the sub-skill interface contract itself changes.

## Layout

- `config/upstreams.json` — current upstream repositories, tested/recommended versions, dependency constraints, UK/personal-use compatibility flags, and explicit exclusions.
- `adapters/` — adapter-specific implementation notes and, as executors are added, their self-contained code/configuration.
- `updates/CHANGELOG.md` — chronological Zoe Animation Studio update record.
- `UPDATE_INDEX.json` — machine-readable pointer to the current animation sub-skill state.

## Update rule

For an ordinary generator/model/version refresh, update files under `Zoeanimation/` first. Avoid touching ZoeOS core unless the stable Zoe Animation sub-skill interface has to change.

Third-party code and model weights are not vendored into this folder by default. Adapters should use official upstream repositories/downloads externally and record compatibility here.
