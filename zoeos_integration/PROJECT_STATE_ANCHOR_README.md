# Project State Anchor (v0.94.0-p8)

`ProjectStateAnchor` gives ZoeOS a deterministic, read-only view of the project bytes it is actually inspecting before another safe build step is prepared.

It first verifies the selected stable artifact against its published `SHA256SUMS.txt` and checks that the artifact belongs to `kalitgirl/ZoeOS`. It then scans regular project files in deterministic order, excluding only known runtime/cache noise, and emits a fingerprinted state envelope. A later envelope can be compared with `diff_project_states()` to surface added, removed, and modified paths.

The repository commit supplied to the component is an **external reference only**. The component deliberately records that it has not proved the inspected bytes are the Git tree for that commit. This prevents ZoeOS from turning a commit label into a false stability claim.

## Safe workflow

1. Select the newest checksum-verified stable artifact and checksum file.
2. Supply the repository commit reference reported by the trusted host or connector.
3. Create a bounded project-state anchor without executing repository code.
4. Retain the anchor fingerprint as review evidence.
5. Before the next safe step, create a fresh anchor against the same stable baseline.
6. Compare the anchors. If files differ, review the delta before planning or packaging another candidate.

## Fail-closed behavior

The component rejects path traversal, ambiguous POSIX paths, backslashes, symlinks, non-regular files, unsupported or foreign stable artifacts, malformed or ambiguous checksums, checksum mismatch, invalid commit references, scan-limit overflow, and tampered snapshot fingerprints.

## Authority boundary

The component cannot execute commands, edit source, persist learning memory, stage or push, merge, deploy, or promote releases. Its learning hooks are advisory evidence only.

## CLI

```bash
python zoeos_integration/project_state_anchor.py \
  --project-root . \
  --stable-artifact releases/v0.94.0-p7/ZoeOS_v0.94.0-p7_stable_step.json \
  --stable-checksum releases/v0.94.0-p7/SHA256SUMS.txt \
  --current-commit <trusted-repository-reference-sha>
```

Successful inspection prints canonical JSON and exits `0`. Rejected input prints a small blocked JSON object and exits non-zero.
