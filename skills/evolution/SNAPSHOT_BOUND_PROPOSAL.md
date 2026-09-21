# Snapshot-bound Evolution proposal preparation

`SnapshotBoundProposalPreparer` is the review-only bridge between the verified Evolution learning snapshot and the existing deterministic proposal engine.

## Safe preparation sequence

1. Obtain an `EvolutionJournal` from the trusted host-owned runtime path.
2. Capture or receive an `EvolutionLearningSnapshot`.
3. Call `verify_current` against the same journal before using any learning value.
4. Normalize candidate inputs under the existing Safe Evolution Proposal Engine rules.
5. Replace only a matching candidate's input confidence with the confidence carried by the current verified snapshot.
6. Bind the exact snapshot fingerprint and journal fingerprint into proposal context.
7. Generate the proposal with `learned_outcomes=[]`; raw mutable development outcomes are not re-trusted by this handoff.
8. Verify the preparation fingerprint, the embedded learning snapshot, the replayed proposal, authority flags, and confidence bindings.
9. Before any later safe-step planning stage consumes the preparation, call `verify_current(preparation, journal)` again. A stale journal blocks the handoff and requires a fresh snapshot and preparation.

## Authority boundary

The preparation is advisory evidence only. It does not edit ZoeOS source, write runtime state, persist memory, run commands, access the network, create branches, stage or push Git changes, merge pull requests, deploy software, or promote a release. A higher-authority host must independently validate any later action.

## Failure behavior

Tampered snapshots, stale journal fingerprints, corrupted journals, malformed candidates, reserved provenance keys supplied by callers, proposal replay drift, altered confidence bindings, and authority escalation all fail closed. No fallback to unverified learning is permitted.

## Why this exists

The Evolution Journal and learning snapshot already let Zoe retain verified outcomes. This component makes the next planning step consume that learning through an exact freshness boundary, so Zoe can increasingly prepare its own next safe improvement without treating remembered confidence as execution permission.
