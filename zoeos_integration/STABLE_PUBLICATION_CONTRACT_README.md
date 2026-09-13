# Stable Publication Contract

`stable_publication_contract.py` is a read-only bridge from ZoeOS's existing numeric stable resolver to a forward-compatible publication model.

## Why it exists

The v0.94.0 stable artifact checksum-binds historical integrity evidence that assumes v0.94.0 remains the newest numeric stable. The v0.94.0-p1 maintenance step therefore preserved that history and called for a future publication contract instead of rewriting it.

This component implements that contract as immutable snapshots. Each snapshot explicitly binds the numeric stable artifact and every maintenance step by exact SHA-256. A later step adds a new snapshot rather than editing a checksum-bound older snapshot.

## Safe workflow

1. Verify the explicit contract snapshot.
2. Refuse successor preparation if an artifact, checksum, path, schema, version, maintenance sequence, or policy rule fails verification.
3. On success, emit deterministic evidence and a bounded learning hook.
4. Use the evidence only to prepare a narrow numeric-successor contract candidate for human/repository review.
5. Still require normal smoke, integrity, and repository CI validation before any promotion.

The verifier uses only the Python standard library. It does not execute project code, edit files, stage commits, push branches, merge pull requests, or promote releases.
