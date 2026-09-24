# ZoeOS development workflow adaptations

Version 0.1.0. These packages translate the supplied Claude Code workflow concepts
into original ZoeOS-specific instructions. Each owns a separate SKILL.md and
schema-v2 manifest in skills/. No recovered TypeScript, internal tool definitions,
or bundled vendor documentation is installed.

## Availability

Ten packages are experimental **instruction workflows** for a development agent
that reads their SKILL.md. Registry discovery makes their metadata visible; it
does not load their instructions into the model or connect an executor. All
entrypoints are null and no ChatBox bindings are added. An explicit
`/skill dev_debug` request will truthfully report that its executor is not
connected. Do not describe these as working slash commands.

Four integration-dependent packages are disabled and omitted from active
discovery. Their planning instructions remain available in the repository.
The manifest permission `files.read` covers reading the package and authorized
inputs only; additional host capabilities listed in metadata are prerequisites
for following later steps, not granted permissions.

To use a workflow now, supply its SKILL.md to the development agent with the
task and authorized inputs. For example: “Use skills/dev-debug/SKILL.md to
diagnose this sanitized startup log.” The agent must use tools already provided
by its host and preserve that host's approval rules.

## Mapping

| Supplied workflow | ZoeOS package | State | Adaptation |
|---|---|---|---|
| batch | [dev-batch](../skills/dev-batch/SKILL.md) | Instruction-only | Bounded change units; no fixed worker count or automatic PR publication. |
| debug | [dev-debug](../skills/dev-debug/SKILL.md) | Instruction-only | Scoped ZoeOS logs and reproducible diagnosis; no automatic logging claim. |
| keybindings-help | [dev-keybindings](../skills/dev-keybindings/SKILL.md) | Instruction-only | Inspect the actual target UI handlers; no assumed Claude shortcut schema. |
| loop | [dev-loop](../skills/dev-loop/SKILL.md) | Disabled | Exact recurrence specification only; trusted local scheduler required. |
| lorem-ipsum | [dev-placeholder-text](../skills/dev-placeholder-text/SKILL.md) | Instruction-only | Bounded synthetic text; distinguish words, bytes, and measured tokens. |
| remember | [dev-memory-review](../skills/dev-memory-review/SKILL.md) | Instruction-only | Proposed memory cleanup; preserve verified evidence and user preferences. |
| schedule | [dev-schedule](../skills/dev-schedule/SKILL.md) | Disabled | Remote-job specification only; scheduler, executor, scoped authentication required. |
| simplify | [dev-simplify](../skills/dev-simplify/SKILL.md) | Instruction-only | Evidence-based code review; preserve authority and validation checks. |
| skillify | [dev-skillify](../skills/dev-skillify/SKILL.md) | Instruction-only | Separate ZoeOS package and manifest; no automatic global installation. |
| stuck | [dev-stuck](../skills/dev-stuck/SKILL.md) | Instruction-only | Scoped job diagnosis; no process termination or external Slack reporting. |
| update-config | [dev-config](../skills/dev-config/SKILL.md) | Instruction-only | Actual ZoeOS consumer/schema; no Claude settings paths or secret literals. |
| verify | [dev-verify](../skills/dev-verify/SKILL.md) | Instruction-only | Real-surface evidence plus mandatory project gates; honest blocked outcomes. |
| claude-in-chrome | [dev-browser](../skills/dev-browser/SKILL.md) | Disabled | Browser task planning only; site-scoped browser adapter required. |
| claude-api | [dev-api](../skills/dev-api/SKILL.md) | Disabled | Optional external-provider design only; keep local-first behavior. |

## Existing host boundaries

- SkillRegistry.discover in zoeos_integration/skill_registry.py discovers manifests
  and skips disabled packages. It does not import entrypoints.
- SkillBinding in zoeos_integration/cognitive_session.py is a separate trusted
  host binding. None is supplied by this adaptation.
- ZoeCodeHost in zoeos_integration/zoecode_host.py retains its preview,
  explicit-confirmation, staged validation, drift, and replay protections.
- Evolution records and DEVELOPMENT_SESSION_INSTRUCTIONS.md remain the source
  for their respective evidence and session rules. A workflow report is not a
  validation receipt, and a checksum is not approval.
- Creator identity, avatar behavior, published release versions, and existing
  skill implementations are unchanged.

Future ChatBox integration must implement a bounded host binding for a specific
workflow, validate its permissions and failure cases, and clearly distinguish
advice from executed effects. Do not activate integrations just by changing a
manifest status or adding model-authored permission flags.

## Provenance and limits

The supplied archive identifies version 2.1.88 of an unofficial reconstructed
snapshot from https://github.com/kalitgirl/claude-code-sourcemap at
`9b69e6c3d740678415ab1e4a246b4d1d3fcccb63`.
Its supplied and independently calculated archive SHA-256 is
`e5e5a77f857054ae29e5c5ef9bdfa22f4630c2b03813d6f8f50e3f89c1ea4480`.
All 77 entries in its internal checksum manifest were verified. This establishes
consistency with the supplied archive, not independent publisher authenticity.

The recovered registry lists 14 named workflows, some behind feature or
internal-user conditions. The archive documents missing dream.ts, hunter.ts,
and runSkillGenerator.ts bodies; no versions of those are fabricated here.
The original archive retains its own rights notice. This change distributes
new workflow instructions and a source mapping rather than that implementation.

The recovery toolkit is not a ZoeOS runtime dependency and is not installed.
External API examples and model metadata from the snapshot are not treated as
current provider documentation.

## Validation

Run from the repository root:

```sh
python tests/smoke_test_skill_package_layout.py
python tests/test_development_skill_adaptations.py
python -m unittest discover -s tests -p 'test_skill_package_layout.py' -v
```

The adaptation tests exercise discovery of instruction packages, exclusion of
disabled integrations, permission readiness, per-package contracts, and
documentation/test references. They do not claim that unimplemented executors
or a running installed app have been tested.

