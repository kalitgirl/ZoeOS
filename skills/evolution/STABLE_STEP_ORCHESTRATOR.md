# ZoeOS Evolution Stable-Step Orchestrator

The Stable-Step Orchestrator is a read-only handoff layer for ZoeOS maintenance work. It lets Zoe inspect the newest versioned stable-step artifact, verify its checksum and immutable predecessor link, fingerprint a bounded set of control files, attach current verified Evolution learning when a journal is supplied, and prepare deterministic instructions for the next safe step.

## What it may do

- Read the local `releases/v0.94.0-p*` stable-step series.
- Verify the newest artifact against `SHA256SUMS.txt`.
- Recheck the newest artifact's immutable predecessor digest instead of trusting the declared base blindly.
- Reject any stable artifact that grants new authority or contains a true authority bit.
- Fingerprint `ZOEOS_SYSTEM_MANIFEST.json`, the Evolution skill manifest, and the newest release artifact/checksum/changelog.
- Attach an `EvolutionLearningSnapshot` only when that snapshot verifies against the current Evolution Journal.
- Emit a deterministic `zoeos.evolution-stable-step-handoff.v1` packet containing the next instruction and the validation commands declared by the stable artifact.
- Replay the inspection to reject stale or tampered handoff packets.

## What it may not do

The orchestrator does not edit source, execute validation commands, write learning, issue approvals, create commits, push, merge, deploy, or promote releases. `validation_executed` remains `false` in its handoff. Learning confidence is advisory evidence only.

## Reusable workflow

1. Verify the newest stable artifact and its checksum.
2. Recheck its exact predecessor artifact digest.
3. Fingerprint bounded project control files.
4. Capture and verify current Evolution learning when a journal is available.
5. Prepare the next instruction from the stable artifact, without inventing a new scope.
6. Carry the declared validation plan forward verbatim and mark it unexecuted.
7. Before any later action, replay `verify_current` and fail closed if project state, stable lineage, or learning has changed.
8. Only after an external trusted executor actually runs the required validation may a later workflow package a new stable artifact, checksum, and changelog.

This component is deliberately separated from mutation-capable ZoeCode and Git hosting logic so future automation can reuse the handoff without silently gaining authority.
