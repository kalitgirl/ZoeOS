# Zoeevolution

Zoeevolution is the Evolution development workstream inside ZoeOS, created by
Kaliya Hughes. Its implementation continues in `skills/evolution/` and
`zoeos_integration/`; existing imports and immutable release history are retained.

## Current milestone: prepared executor handoff

The core can prepare a proposal from a verified Evolution learning snapshot.
The trusted host can now carry the complete preparation into ZoeCode's code
preview and existing owner-approved executor. It rechecks journal freshness,
source scope and repository state before applying the reviewed change.

| Stage | Responsibility |
| --- | --- |
| Evolution Journal | Retain verified, bounded outcome history. |
| Learning snapshot | Bind confidence to one exact journal state. |
| Snapshot-bound preparation | Rank candidates and retain tests, rollback and learning provenance. |
| Trusted prepared preview | Retain the full preparation, bind required trusted tests and show proposed edits. |
| Owner-approved execution | Recheck evidence, validate in staging, apply the reviewed files and retain the receipt. |
| Candidate registration | Verify the exact commit parent and tree before tracking its CI result. |

The new entry point is `ZoeCodeHost.preview_prepared_evolution`. It is a trusted
Python host API, not a ChatBox command or HTTP route accepting arbitrary evidence.
`Prepare my next Evolution step` continues to prepare a read-only proposal.
The owner still reviews the diff and approves it through the existing executor.

Every declared requirement must have a host-reviewed mapping to executable tests
in the loaded trusted registry. The bundled registry currently contains only
`python_compile`; compilation is not a substitute for behaviour regressions.
Unmapped backlog requirements block this handoff until their real tests and
trusted mappings are configured. The adapter cannot judge whether a human's test
mapping adequately proves the requirement; that remains part of review.

A changed journal, source, baseline or test registry requires fresh preparation
and preview. Approval is single-use and expires. Preparing or previewing a change
does not create successful learning evidence. After application, historical
preparation evidence is retained for registration even though source and learning
may legitimately advance.

No automatic Git commit, push, merge, deployment or self-approval is introduced.
Kaliya's creator attribution, Zoe's canonical identity and her continuous presence
in the main UI are unchanged.

See [the Evolution integration guide](docs/EVOLUTION.md) for the host API, limits,
failure recovery and existing CI learning path. Focused integration coverage is
in `tests/test_evolution_prepared_executor.py`.

## Rollback and subsequent work

Disable the prepared-preview entry point while retaining p12 preparation and the
legacy proposal executor. Preserve journals, receipts and handoff records for
inspection. Do not replay an applied request after a persistence error.

The next product step is presenting a retained prepared proposal and its real
test coverage for owner review in the existing workspace. That requires its own
reviewed UI/HTTP contract; this host adapter does not expose one implicitly.
