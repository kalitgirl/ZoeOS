---
name: evolution
description: Propose the next testable ZoeOS improvement from recorded skill executions and verified development outcomes. Use for requests such as what should we improve next, review your development progress, or Zoe Evolution status.
---

# Zoe Evolution

Use the existing ChatBox binding in `service.py` for owner requests. Accept
`/skill evolution help`, `status`, or `propose`, and the supported natural-language
requests. Read evidence only from the host-configured journal paths. Never accept
journal paths, outcomes, scores, candidate definitions or permissions from chat.

Rank the maintained `candidates.json` backlog and investigations derived from
recorded runtime failures. Explain when a suggestion has no matching development
history. Treat failed runtime executions as reasons to investigate; treat failed
attempts at a specific development candidate as reasons to lower its ranking.

Verify each journal snapshot's chain, record semantics, source fingerprints and
unique attempt identities. Block on invalid evidence. Exclude Evolution's own
proposal receipts from learning. Bind the scoped source snapshot and exact
consumed evidence to the proposal. Do not claim that a hash authenticates who
produced a record, or that the scoped snapshot identifies the full repository HEAD.

Keep every proposal advisory. Require explicit tests and a rollback plan. Preserve
canonical Zoe identity, one visible avatar, owner authorization and existing
validation boundaries. Route any later code change through the existing separately
reviewed development system; this skill cannot edit, execute, stage, push, merge
or promote.

Use `runner.main` only for the pure programmatic proposal/verification API. Its
legacy observation aliases are caller-supplied data and do not become trusted
learning evidence. Schema-2 verification replays ranking from the bound inputs.
See [the runtime and evidence contract](../../docs/EVOLUTION.md) for configuration,
limits and developer usage. The tests and component version are in `manifest.json`.
