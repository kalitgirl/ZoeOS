# Anchor-Bound Safe-Step Planner

`AnchorBoundSafeStepPlanner` connects the review-only SafeStepPlanner to the
v0.94.0-p8 `ProjectStateAnchor` without granting execution or persistence authority.
This is an unpublished component change, not a p9 or p10 release. Those published
releases and their integrity tests remain unchanged.

## Verified p8 planning path

Use `inspect_and_plan_from_verified_p8(root, memory_path=...)`. It calls the existing
`inspect_and_plan` verifier with `STABLE_PUBLICATION_CONTRACT_ANCHOR_BOUND_P8.json`,
the p8 artifact and its checksum. The new contract verifies the immutable numeric
0.94.0 artifact and the contiguous p1–p8 maintenance chain. It does not declare p8
the latest release or modify historical planner defaults. The default learning
memory is the existing `SAFE_STEP_LEARNING_MEMORY_V0940P3.json`; hosts may supply
another reviewed memory path. A failed latest learning entry remains blocking.

The resulting `0.95.0` candidate is an advisory numeric-successor proposal only.
It is not a release allocation, promotion decision, or permission to implement.

```python
from zoeos_integration.anchor_bound_planner import (
    inspect_and_plan_from_verified_p8,
    inspect_and_prepare_anchor_bound_plan,
    revalidate_anchor_bound_plan,
)
from zoeos_integration.project_state_anchor import snapshot_project_state

# root and current_commit come from the host's selected project and revision.
inputs = {
    "stable_artifact": "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json",
    "stable_checksum": "releases/v0.94.0-p8/SHA256SUMS.txt",
    "current_repository_commit_sha": current_commit,
}
retained = snapshot_project_state(root, **inputs)
plan = inspect_and_plan_from_verified_p8(root)
bundle = inspect_and_prepare_anchor_bound_plan(
    root, plan=plan, retained_anchor=retained, **inputs,
)
# Immediately before a later handoff, update inputs' external commit reference
# from the host, then re-scan. Do not replace retained with an unreviewed snapshot.
verification = revalidate_anchor_bound_plan(bundle, plan, retained, root, **inputs)
```

## Fail-closed handoff

- Plan fingerprints and the exact five-field, false-valued SafeStepPlanner
  authority mapping are checked even for blocked plans. Unknown capabilities,
  missing capabilities and values such as `0` are rejected.
- Genuine upstream failures do not need a candidate or gates. They produce
  deterministic blocked review evidence and can never yield `verified: true`.
- A ready upstream plan containing `reason` is contradictory and is rejected,
  even when that value is empty, null or false. Blocking evidence is never dropped
  to manufacture a ready handoff.
- Ready candidates must contain exactly the five SafeStepPlanner candidate
  fields, with `numeric_stable_candidate` kind, canonical numeric base, the
  planner's next-minor successor, and the anchor's exact maintenance version/digest.
- The mandatory anchor gate counts toward the maximum of 32 unique gates.
- Both filesystem entry points enforce positive integer scan budgets of at most
  10,000 files and 100,000,000 bytes before reading the workspace. Callers may
  lower these budgets, but cannot increase the policy ceilings. Booleans,
  fractional values and out-of-range budgets are rejected rather than clamped.
- `prepare_anchor_bound_plan` only binds supplied historical snapshots for review.
  Use `inspect_and_prepare_anchor_bound_plan` to inspect current bytes.
- `revalidate_anchor_bound_plan` now requires the project root, stable artifact,
  checksum and current external commit reference. Its former snapshot-only
  signature is intentionally unsupported. It re-reads the filesystem and
  reconstructs the entire ready bundle; blocked bundles, added/removed/modified
  files, tampering and changed commit references fail closed. Catch
  `AnchorBoundPlannerError` or `ProjectStateAnchorError` and stop the handoff.

Verification describes the scan at that moment, not a filesystem lock. Revalidate
again if work is delayed or the project changes. Fingerprints bind content, not a
signer's identity. The host must retain reviewed inputs and enforce its independent
approval and execution boundaries. Repository commit SHAs are external references;
the planner never claims that a SHA identifies the inspected tree.

## Validation

From the repository root, with no `PYTHONPATH` setup required:

```sh
python tests/smoke_test_v0940_anchor_bound_planner.py
python tests/smoke_test_v0940_anchor_bound_planner_contract.py
```

The contract smoke also runs the focused command in a subprocess without
`PYTHONPATH`. Repository CI discovers both through `tests/smoke_test_v*.py`.
Published p9/p10 integrity checks continue to validate their original components.

## Learning and permissions

Successful and blocked preparations expose a bounded `learning_hook` as evidence
only. Durable updates still require the existing reviewed learning boundary.
This component does not edit files, execute commands, call the network, persist
memory, stage or push changes, merge branches, deploy builds, or promote releases.
