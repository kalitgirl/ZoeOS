# Zoe Cognitive Core 1.21.5.5.19.55.12.36

- Added `CycleCheckpointLedger`.
- Adds fingerprint-bound ordered checkpoints to the .12.35 self-improvement cycle.
- Allows safe cycle resumability without silently skipping completed validation stages.
- Stops the cycle immediately on a failed checkpoint and rejects out-of-order or tampered ledgers.
- Adds no execution or repository-mutation authority.
