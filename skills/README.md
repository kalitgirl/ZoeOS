# ZoeOS Skill Packages

Every ZoeOS skill owns a separate, self-contained folder:

```text
skills/<name>/
|-- SKILL.md       Human-readable purpose, routing guidance, and invariants
`-- manifest.json  Machine-readable runtime contract
```

Runtime code, references, assets, and other files may live in the same skill folder when that skill needs them. Repository validation rejects a skill manifest without its own non-empty `SKILL.md`.

## ZoeSurfaceCorrect

The main ChatBox connects to [ZoeSurfaceCorrect 0.1.0](surfacecorrect/README.md)
for tattoo-reference planning, verification, and bounded local correction.
Open the owner-session launch link, then enter `/skill surfacecorrect help`.
Verification requires Pillow; correction also requires configured local
ImageGen model weights. See [integration validation](../docs/SURFACECORRECT_INTEGRATION.md).

## Adding a skill

1. Create `skills/<name>/SKILL.md` with YAML frontmatter containing `name` and `description`.
2. Create `skills/<name>/manifest.json` using `SKILL_MANIFEST_SCHEMA.json`.
3. Keep `user_surface` as `single_chatbox` and `independent_app` as `false`.
4. Declare inputs, outputs, permissions, internet requirements, and at least one deterministic test.
5. Run `python tests/smoke_test_skill_package_layout.py` and the tests declared in the manifest.

The runtime-validation workflow runs the package check in its own **Validate separate skill packages** step, independently of the versioned smoke-test filename pattern. It also runs `python -m unittest discover -s tests -p 'test_skill_package_layout.py' -v` to verify rejection of incomplete or malformed packages.

The package check requires both files, a matching frontmatter name, a description, an instruction body, and a unique skill ID. It checks disabled packages too. These are repository checks; manifest-only runtime discovery remains compatible with historical callers and temporary fixtures.

ZoeOS discovers valid packages automatically. `SKILL_REGISTRY.json` is a compatibility snapshot, not the source of truth, so adding a skill does not require a central registry edit. Invalid packages and duplicate `skill_id` values are rejected. Disabled skills remain packaged but are not added to the active runtime registry.

## Development workflow adaptations

See [the adaptation mapping](../docs/DEVELOPMENT_SKILL_ADAPTATIONS.md) for ten
experimental instruction workflows and four disabled integration-dependent
packages adapted from the supplied Claude Code bundle. These packages guide
development agents; they have no executable entrypoints or ChatBox bindings.
Registry discovery alone does not make a workflow executable.
