# Project State Anchor (v0.94.0-p6)

## Purpose

`ProjectStateAnchor` gives ZoeOS a deterministic, read-only view of the project bytes it is actually inspecting while keeping **stable release identity** separate from **repository HEAD identity**.

The component first verifies the exact SHA-256 of a packaged stable artifact against its `SHA256SUMS.txt`. It then walks the project tree without executing repository code, hashes regular files in sorted order, and emits a fingerprinted snapshot. A second snapshot can be compared with `diff_project_states()` to identify added, removed, and modified paths before another safe step is prepared.

## Safe workflow

1. Verify the stable artifact/checksum pair.
2. Supply the exact repository commit SHA as evidence. The module does not discover or trust it implicitly.
3. Create a bounded project-state anchor.
4. Retain its fingerprint as review evidence, not as promotion authority.
5. Before another safe step, create a fresh anchor and compare it with the retained one.
6. If any path changed, review the delta before planning or packaging the next candidate.

## Fail-closed rules

The scanner rejects symlinks, unsafe relative paths, malformed or ambiguous checksum entries, checksum mismatches, invalid commit identities, non-regular paths, file-count overflow, total-byte overflow, and tampered snapshot fingerprints. Runtime/cache directories such as `.git`, `__pycache__`, `.venv`, `node_modules`, and test caches are deliberately excluded so transient tooling state does not masquerade as source drift.

## Authority boundary

This component does **not** execute project commands, edit files, persist learning memory, stage or push changes, merge branches, or promote releases. Its learning hook is advisory evidence only.

## Example

```bash
python3 zoeos_integration/project_state_anchor.py \
  --project-root . \
  --stable-artifact releases/v0.94.0-p5/ZoeOS_v0.94.0-p5_stable_step.json \
  --stable-checksum releases/v0.94.0-p5/SHA256SUMS.txt \
  --current-commit <exact-commit-sha>
```

A successful invocation prints canonical JSON and exits `0`. A rejected state prints a small blocked JSON object and exits non-zero.
