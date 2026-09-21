---
name: evolution
description: Propose the next testable ZoeOS improvement from recorded skill executions and CI outcomes, preserving persistent learning. Use for requests such as what should we improve next, review your development progress, or Zoe Evolution status.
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

Keep the ChatBox binding read-only. Use `ci_learning.register_change` only from a
trusted development host that retains the proposal, baseline, candidate commit
and development authorization decision. Let the separate host synchronizer read
completed GitHub runtime validations into the existing Evolution Journal. Bind
repository, workflow, revision and run attempt; retain earlier failed reruns.
Treat incomplete, cancelled and skipped validations as neutral. Report sync errors
and use only previously verified history while GitHub is unavailable.

Preserve the existing `runner.main` journal actions for trusted host compatibility;
never route them from chat. Persist CI imports only in the existing bounded
`.zoeos_runtime/evolution/evolution-journal.json`. Serialize writers and preserve
idempotence even at capacity. Keep the original journal confidence calibration
visible, but use each CI outcome once in ranking. Retain older metadata-only
records without inventing missing commit or authorization bindings.

Use `runner.main` proposal/verification actions for caller-supplied inputs. Its
legacy observation aliases do not become trusted learning evidence. Schema-2
verification replays ranking from the bound inputs. Treat fingerprints as integrity
checks, not authentication, test execution proof, or permission to act.
See [the runtime and evidence contract](../../docs/EVOLUTION.md) for configuration,
limits and developer usage. The tests and component version are in `manifest.json`.
