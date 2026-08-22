# Zoe Cognitive Core 1.21.5.5.19.55.12.29

- Added `SelectedCandidateBindingGate`.
- Binds the verified .12.28 selected candidate to an exact clean project snapshot.
- Rejects stale snapshot bindings, tampered selections, dirty snapshots, and missing selected files.
- Allows only blocker-free bindings to advance to execution planning.
- Emits a deterministic SHA-256-fingerprinted binding decision.
- Adds no execution or repository-mutation authority.
