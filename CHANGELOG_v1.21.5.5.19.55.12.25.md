# Zoe Cognitive Core 1.21.5.5.19.55.12.25

- Added `PreparationPacketBindingGuard`.
- Binds learned next-step preparation to an exact clean project snapshot.
- Requires explicit changed-file scope, smoke/integrity tests, and rollback instructions before candidate generation.
- Rejects files outside the bound snapshot, network dependencies, destructive steps, untrusted commands, and promotion-required work.
- Emits a deterministic SHA-256-fingerprinted candidate-generation readiness decision.
- Adds no execution or repository-mutation authority.
