# Project-state PR reconciliation — 24 September 2026

PRs #318 and #325 are historical alternatives for the p6 slot. They must not
overwrite the later published release lineage or replace the current p8
project-state implementation. Their branches and commit history are retained.

Reviewed heads:

- #318: `c1697523cbe97547863eac60189e81a4a757effe`
- #325: `778274ac56ad4fc420eeb1978c48efd44df36543`
- Current main: `ca7a198fdaab62963dfdbbbce8b69d7819a2da6f`

PR #327, merged as `608b06c491129e4680b82eea5e7a5baab74141cb`,
already carried the applicable project-state hardening into main. The review
below checks current source and tests rather than treating old resolved flags
or old CI results as proof.

| Historical finding | Current implementation and evidence |
| --- | --- |
| Unbounded file reads | Size checked before opening; bounded incremental hashing; `test_sparse_file_rejected_before_open` |
| Windows traversal and non-string paths | `_safe_relative` rejects native drive/backslash paths and non-string values; identity and path regression tests |
| Recursive depth and unbounded enumeration | Descriptor stack, depth cap, streamed entry limit; deep-tree and enumeration tests |
| Missing snapshot identity | Repository, stable identity, revision, paths and fingerprints validated before delta preparation |
| Non-UTF8 filenames | Reversible escaped JSON encoding; `test_non_utf8_filename` |
| Worktree `.git` file | Regular metadata file excluded; `test_worktree_metadata` |
| Symlink replacement race | Descriptor-relative no-follow traversal and identity checks; replacement-during-open test |
| Stable artifact changes during scanning | Stable binding rechecked; `test_stable_change_during_scan` |
| Ignored names hiding unsafe entries | Symlinks rejected and `.DS_Store` directories traversed; this follow-up also rejects FIFO/special files before applying regular-file exclusions |
| Ambiguous checksums | This follow-up parses the exact sha256sum separator/mode/filename shape, including rejecting repeated binary markers |

Two paths exist only on the old branches:

- `tests/smoke_test_v0940p6_project_state_anchor.py`: its 15 behavioral cases
  are superseded by `tests/smoke_test_v0940p8_project_state_anchor.py` and
  `tests/test_project_state_anchor_hardening.py`. Old fixtures lack the required
  repository identity and refer to the superseded p6 packaging.
- `zoeos_integration/PROJECT_STATE_LEARNING_RULES_V0940P6.json`: all four rules
  are covered, with stronger repository-reference separation and runtime-noise
  handling, by `PROJECT_STATE_LEARNING_RULES_V0940P8.json`. Neither grants
  learning persistence authority.

The remaining PR changes target the old p6 release, its integrity test, and the
scanner's implementation, manifest, policy and README. Current equivalents
exist on main. No unique runtime feature needs resurrection from either branch.
The immutable p6 release already on main remains unchanged.

Validation for this follow-up: all 14 hardening tests and all 16 p8 project-state
tests passed locally, as did p8 release integrity. The new checksum/special-file
cases reproduced six failing subcases before the implementation fix. GitHub CI
must validate this follow-up independently; it is not a claim that the historical
PR heads now pass.

Retire #318 and #325 as superseded without merging their conflicting release
artifacts or deleting their branches. Review any further scanner changes in the
current follow-up PR.
