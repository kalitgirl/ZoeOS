# Evolution 0.2: working local proposals

Evolution is connected to the existing Cognitive Core and ChatBox. It works
without a model provider or API key. The same Zoe avatar remains in the interface.

## Use

Open ZoeOS through its normal owner-session launch link and ask:

- **What should we improve next?** — a ranked improvement proposal.
- **Review your development progress** — counts of usable recorded outcomes.
- **Zoe evolution help** — supported requests.
- `/skill evolution status` or `/skill evolution propose` — explicit equivalents.

The reply includes the suggested change, its evidence or backlog basis, required
tests and rollback plan. The host returns the full structured proposal inside a
real `SkillExecutionReceipt`. Invalid evidence produces a failed receipt, not a
successful-looking suggestion. `GET /api/evolution/health` reports connection and
component version through the same owner-session gate.

These requests read local history. The existing session token, origin checks and
`files.read` permission remain necessary. Chat cannot supply journal paths,
observations, scores, candidate definitions, approval tokens or execution authority.

## Evidence and ranking

`service.EvolutionRunner` reads two existing journal formats, without creating a
second learning store:

| Source | Host default | Use |
| --- | --- | --- |
| `ExecutionLearningLedger` | `.zoeos_runtime/execution_learning.jsonl`, or the existing `ZOEOS_EXECUTION_LEDGER` setting | Recorded failed/blocked skill executions produce bounded investigation candidates. |
| `VerifiedOutcomeJournal` | `.zoeos_runtime/verified_development_outcomes.jsonl`, or `ZOEOS_EVOLUTION_OUTCOMES` | Matching development successes/failures adjust a candidate's score. |

The existing runtime already records connected skill executions. Development
outcomes must be supplied by a trusted host producer through
`make_outcome_evidence` and `VerifiedOutcomeJournal.append_verified`. There is no
chat endpoint for writing outcomes, and this release does not automatically turn
CI results into development outcomes. That ingestion adapter is a declared backlog
candidate rather than a claimed capability.

Every journal is read once into a bounded snapshot. Evolution verifies its hash
chain, sequence and schema before consuming records. Development records are also
reconstructed into their original evidence schema, checked against their evidence
fingerprint, and checked for valid outcome/validation/authorization semantics.
Execution records must have consistent status, started/succeeded and readiness
flags. Identical attempt/execution IDs count once; conflicting repeats block the
request. Evolution's own suggestion receipts do not count as development success
or create further investigation candidates.

Current limits: 4 MiB and 4,096 records per journal. The last 256 unique relevant
records are used from each source, with scanned/used counts returned explicitly.
The complete bounded chain is checked before applying this window. Exceeding a
limit blocks the request; archive/rotate journals through a trusted host process.
Records outside the window remain on disk. Corrupt history never silently falls
back to an apparently evidence-based proposal.

The maintained `skills/evolution/candidates.json` supplies at most 32 backlog
candidates; up to 32 skill investigations can be added. Without matching history,
Evolution identifies its recommendation as a backlog suggestion. Future work must
update this catalogue when an item is implemented.

The base score is:

`0.30*benefit + 0.25*confidence + 0.20*testability + 0.15*reversibility - 0.35*risk`

Matching development outcomes add
`clamp(0.04*successes - 0.06*failures, -0.20, 0.12)`.
Ties resolve deterministically by confidence then candidate ID. Only the exact
candidate key receives that adjustment. A failed runtime task increases the
priority of **investigating** its problem; a failed development attempt reduces
the score of **repeating that candidate**. These are distinct signals.

## Proposal contract

The pure `skills.evolution.runner:main` entrypoint accepts `action`, `observations`,
`candidates`, `component_version`, and `proposal`. The historical aliases
`verified_outcomes`, `improvement_candidates`, and `proposal_for_verification`
remain accepted; contradictory aliases fail. Caller-supplied observations are
bound to the proposal but do not become trusted learning evidence, regardless of
the legacy alias's name.

Schema-2 proposals retain the normalized candidate inputs, exact observations,
validated development outcomes, ranked candidates, scoped source hashes and
consumed journal record hashes. Verification reconstructs the proposal and checks
all derived scores, winner, learning summary and authority flags. Invalid types,
non-finite scores, missing tests, missing rollback and protected-invariant changes
are rejected. Schema-1 artifacts remain checkable with stricter candidate and
score validation, but lack schema-2's replayable inputs.

A fingerprint proves internal consistency, not producer authenticity, truth of a
reported test run, or permission to execute. The host-owned journal paths are the
source boundary. The recorded source snapshot covers the listed Evolution inputs
and shared modules, not the complete repository HEAD. Historical development
records retain their own baseline and resulting commit identities.

Every proposal remains advisory. No code edits, process execution, Git operations,
merges or release promotion are performed. A future executor must independently
revalidate source identity, current state, tests and owner authorization. This
release does not provide background self-modification, training of model weights,
or deployment to an already-installed iPhone/iPad app.

## Validation

The normal runtime workflow explicitly runs:

```sh
python tests/smoke_test_evolution_skill_v001.py
python -m unittest discover -s tests -p 'test_evolution*.py' -v
```

Coverage includes real loopback HTTP/ChatBox requests, the existing owner-session
and permission gates, empty history, runtime failures, development-driven ranking,
duplicate/conflicting evidence, corruption, journal bounds, provenance changes,
restart continuity, input aliases, rehashed semantic tampering and absence of
repository/network actions. Fixtures use the existing journal writers; no model
backend or external service is needed.
