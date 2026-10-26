# si23: Evidence-backed next-step work order (read-only)

This component converts an independently pinned **si22 integration review** into
one actionable, **non-executable** work order. It does not turn a development
candidate into a stable ZoeOS application release.

## Trusted-host runbook

1. Verify candidate and parent ZIPs independently and run the si22 readiness
   gate with real host-observed application test statuses, never guessed passes.
2. Obtain the SHA-256 of the **complete si22 report** from trusted host state,
   separately from the report being supplied. Do not treat the report's embedded
   fingerprint or candidate's own manifest as independent authentication.
3. Independently observe the exact connected repository branch and commit SHA;
   provide UTC observation and current timestamps, at most 300 seconds apart.
4. Call `prepare_integration_work_order` with independently authenticated report
   pin, candidate ZIP hash, repository identity, branch/ref, commit SHA and
   optional bounded, host-kept attempt history. The component does not fetch
   secrets, inspect arbitrary directories or run project commands.
5. Verify the deterministic work-order fingerprint. Perform the proposed
   validation manually or with a separately approved, audited host runner.
   Record real success/failure as a host-attested outcome before a fresh review.
6. A `fail` always supersedes `not_run`. For each gate, process trusted-host
   attempt receipts in **oldest-to-newest order**. Three consecutive failures
   of the target gate trigger owner review. A later pass for that gate resets
   its streak, while other gates' outcomes do not. The total failure count is
   still retained separately for diagnostic history.
   An all-`pass` review *still* only recommends explicit owner review.

## Contract and failure learning

- Exact si22 schema, fields, false authority flags, gate order, reason codes,
  candidate/repository binding and SHA-256 digests are checked fail-closed.
- A Git branch and SHA are observation bindings, **not** authorization to push.
- Attempts accept only named gates, exact pass/fail outcomes, and bounded unique
  host-issued attempt IDs; they are not executable instructions or validated
  proof of test execution. The report now includes a SHA-256 of **all ordered
  attempt receipts** so reports generated from different history contents do
  not accidentally share the same work-order fingerprint. This SHA-256 is an
  integrity fingerprint, **not** a signature or independent attestation.
- If a trusted host cannot establish attempt order or provenance, supply no
  attempts and do not infer retry history from a model response. Do not deduce
  that a newer pass occurred merely because the current gate status says pass.
- The output has a proposed `learning_hook`, no memory-write capability, and no
  mutable state. ZoeOS can use it to decide *what to inspect next*, but a
  trusted host and owner still control checks, commits and promotion.
- This is a developer source-overlay component, not production integration.

## Smoke example

Feed si22's `blocked_incomplete_validation` report with all seven gates
`not_run`. The first work order must target `source_review`; no gate is marked
passed, no approval is created, and the reported Git ref stays pinned.
