# ZoeOS Evolution Learning Snapshot v0.1.0

## Purpose

`EvolutionLearningSnapshot` is a read-only handoff between the persistent verified-outcome Evolution Journal and later safe-step planning. It turns the journal's already-verified status into a deterministic, fingerprinted learning snapshot without granting any authority to edit ZoeOS, run commands, perform Git actions, merge, deploy, or promote a release.

## Required workflow

1. Read learning only through `EvolutionJournal.status()`.
2. Refuse capture when journal verification is not explicitly successful.
3. Bind every snapshot to the exact current `journal_fingerprint`.
4. Include only bounded summary evidence: outcome counts, rollback count, and per-candidate advisory confidence.
5. Fingerprint the complete snapshot deterministically.
6. Before any planner consumes a snapshot, run `verify_current()` against the current journal.
7. Treat stale, tampered, malformed, or journal-corrupt evidence as a hard stop. Never fall back to unverified learning.
8. Treat confidence as advisory evidence only. It must not bypass deterministic candidate scoring, required tests, rollback planning, protected invariants, or validation gates.

## Authority boundary

The component has no network requirement, performs no writes, and grants no repository, source-modification, execution, staging, push, merge, deployment, or promotion authority. A later orchestration step may consume a *currently verified* snapshot as one bounded input to proposal preparation, but that later step must preserve these authority limits and all existing validation gates.

## Learning rule

Verified outcomes may inform what ZoeOS prepares next, but evidence freshness is part of the learning itself. When the underlying journal changes, the old snapshot is stale and must be regenerated rather than silently reused.
