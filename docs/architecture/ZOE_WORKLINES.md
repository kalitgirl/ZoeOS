# ZoeOS Canonical Worklines

ZoeOS is one product and one repository. Each major ability is developed in an isolated skill or subsystem workline so improvements do not create competing copies of Zoe.

## Merge rule

**Newest verified implementation wins.**

Recency alone is not enough. Prefer, in order:

1. Current code on the canonical `kalitgirl/ZoeOS` main lineage that has passed its declared validation.
2. A newer verified skill branch intended for that canonical lineage.
3. A verified external/standalone artifact only for functionality that is absent from the newer repository implementation.
4. Older snapshots only as historical/reference material.

Never copy a whole older standalone package over a newer skill or shared runtime.

## Chat/workline rule

Use a separate development chat for each skill listed in `ZOE_WORKLINE_INDEX.json`. A chat owns its listed paths. Shared-runtime changes are allowed only when required to integrate that skill and should remain small and tested.

A separate chat does **not** mean a separate repository or a second canonical release line. All accepted skill work returns to `kalitgirl/ZoeOS`.

## Skill layout

Every runtime skill follows:

```text
skills/<name>/
├── SKILL.md
├── manifest.json
└── skill-owned code/assets as needed
```

The latest `main` implementation must not be replaced by an older chat artifact just because the older artifact has a larger-looking version number.

## Legacy artifacts

Legacy standalone builds are evidence and recovery material. They are not parallel ZoeOS products. Useful missing capabilities can be selectively ported after comparison and testing.
