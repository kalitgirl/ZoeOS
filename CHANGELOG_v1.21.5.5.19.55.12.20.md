# Zoe Cognitive Core 1.21.5.5.19.55.12.20

- Added `SnapshotDriftGuard`.
- Compares two verified ZoeOS self-inspection snapshots.
- Detects branch, HEAD, working-tree, added-file, removed-file and modified-file drift.
- Blocks reuse of stale bound plans whenever project state changes.
- Emits a SHA-256-fingerprinted drift decision.
- Adds no execution or repository-mutation authority.
