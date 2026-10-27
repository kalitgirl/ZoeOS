# si25: Scoped and independently pinned attempt-history planning

ZoeOS can prepare a **read-only** application-validation work order while
refusing to mix failures from different builds. This is a strict, opt-in
wrapper around the si24 planner, which remains backward-compatible.

## Trusted-host sequence

1. Independently verify the si22 readiness report and candidate ZIP.
2. From an authenticated repository connector, observe the exact repository,
   `refs/heads/...` ref and full Git SHA-1 commit. Retain the observation time.
3. Maintain host-issued, chronological test receipts with exact keys
   `attempt_id`, `recorded_at_utc`, `repository`, `ref`, `commit_sha1`,
   `candidate_sha256`, `gate`, `outcome`. Use only real pass/fail results.
4. Preserve the **independent SHA-256** of the full ordered receipt array in a
   trusted host record *before* handing ZoeOS a copy of the array.
5. Call `prepare_scoped_integration_work_order`, supplying the receipt array,
   independent history pin and all independently observed si24 work-order
   inputs. Never invent or self-certify the external pin.
6. Review its single proposed action and evidence fingerprint. Do not execute
   project commands, write memory, commit, merge or deploy without owner review.

## Fail-closed rules

- Missing/malformed independent pin, changed array, extra fields, duplicate
  attempt IDs, non-UTC time, overlapping or out-of-order timestamps, later-than-
  observed receipts and repository/ref/commit/candidate mismatches all fail.
- Entire receipt scope must match the current candidate. Historical receipts
  from prior commits or candidates must not influence the current failure
  streak or the three-retry escalation rule.
- Strictly increasing second-resolution timestamps make retry ordering clear;
  include at most 16 entries. No attempt list is valid without its trusted pin,
  including an empty array (SHA-256 of the canonical UTF-8 bytes `[]`).
- Full output is deterministically fingerprinted. Authority flags remain
  `false`, proposed learning is **not** written, and all-pass validation still
  only requests owner review.
- SHA-256 is **integrity**, not authentication. The component does not check
  provider signatures, truth of test runs, Xcode, CI, worktree cleanliness,
  stable release quality or code-execution safety.

**Status:** Source-overlay candidate. Actual app integration and platform
validation still required. The si24 API remains available for older callers,
but new trusted-host orchestration should prefer this scoped variant.
