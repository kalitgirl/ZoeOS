# Adding a ZoeOS Skill

Add `skills/<name>/manifest.json` using `SKILL_MANIFEST_SCHEMA.json`.

ZoeOS v0.8 discovers valid manifests automatically, so a new skill does not require editing the central registry.

Rules:
1. Keep `user_surface` as `single_chatbox`.
2. Keep `independent_app` false.
3. Declare inputs, outputs, permissions and internet requirements.
4. Declare at least one deterministic test.
5. Invalid manifests are rejected.
6. Duplicate `skill_id` values are rejected rather than silently replacing an existing skill.
7. Disabled skills are not added to the active registry.
