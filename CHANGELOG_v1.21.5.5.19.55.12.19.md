# Zoe Cognitive Core 1.21.5.5.19.55.12.19

- Added `SelfInspectionSnapshotBuilder`.
- Converts observed repository state into a deterministic SHA-256-fingerprinted project snapshot.
- Rejects path traversal, duplicate paths, malformed hashes, invalid sizes, and missing repository identity.
- Binds results to repository, branch, and exact HEAD SHA.
- Adds no execution or repository-mutation authority.
