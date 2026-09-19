# Anchor-Bound Safe-Step Planner (v0.94.0-p9)

`AnchorBoundSafeStepPlanner` connects the existing review-only SafeStepPlanner to the v0.94.0-p8 `ProjectStateAnchor` without granting ZoeOS any new execution authority.

## Safe preparation flow

1. Start from a checksum-verified stable artifact and retain its `ProjectStateAnchor` snapshot.
2. Produce the ordinary advisory `zoeos.safe-step-plan.v1` using the existing planning/learning path.
3. Re-scan the project tree with `inspect_and_prepare_anchor_bound_plan` immediately before handoff.
4. If any regular-file bytes changed, return a deterministic blocked result containing the added/removed/modified path delta. Do **not** silently accept a refreshed anchor.
5. If the state is unchanged, seal the stable artifact digest, upstream plan fingerprint, exact project-state/tree fingerprints, required gates, and external repository commit reference into one review-only bundle.
6. Before a later handoff, reconstruct the bundle with `revalidate_anchor_bound_plan`. A mismatch blocks the handoff.

## Learning behavior

Both successful and blocked preparations expose a bounded `learning_hook`. The hook is evidence only. It has no memory-persistence authority and is intended to pass through the existing verified learning admission boundary before any durable memory update.

## Safety boundary

This component is read-only. It does not edit project files, execute tests or commands, call the network, persist memory, stage or push Git changes, merge branches, deploy builds, or promote releases. The repository commit SHA is retained only as an external reference; this component never claims that the SHA cryptographically identifies the inspected file tree.
