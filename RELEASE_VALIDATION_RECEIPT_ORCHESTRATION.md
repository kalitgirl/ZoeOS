# Release Validation Receipt Orchestration v1.0

Use this sequence for a bounded ZoeOS self-development step when a trusted repository validation workflow is available.

1. Start from the newest checksum-verified stable artifact and preserve any newer verified repository work that is intentionally in scope.
2. Prepare one bounded candidate on an isolated branch. Do not label the candidate stable yet.
3. Run the repository's trusted validation workflow on the exact candidate head.
4. Do not construct a receipt from a queued, in-progress, cancelled, skipped, neutral, timed-out, action-required, or failed run.
5. After the trusted run is actually completed with conclusion `success`, pass only the trusted workflow result fields into `build_release_validation_receipt`.
6. Bind the receipt to the exact repository identity, workflow name, run id, run number, event, and candidate commit SHA. The receipt fingerprint must cover those fields and the success state.
7. Immediately before packaging, call `verify_release_validation_receipt` or `verify_release_validation_receipt_file` with the exact implementation candidate SHA. Stop if the fingerprint, workflow identity, run identity, repository identity, policy version, success state, authority, or candidate binding is inconsistent.
8. Package the verified receipt beside the next stable artifact and include its fingerprint and implementation candidate SHA in the stable-step metadata.
9. Checksum the stable-step artifact and add a concise changelog only after the implementation receipt verifies for packaging.
10. Run the repository validation workflow again on the exact packaged head. The implementation receipt does not prove that packaging itself is valid.
11. Promote or merge only after the packaged head passes all required regression, integrity, browser/runtime, local-API, stable-lineage, and release-integrity checks.
12. Preserve the distinction between evidence and authority: the receipt module can inspect and validate evidence, but it cannot execute commands, edit files, stage or push changes, merge branches, or promote releases.

A failed implementation validation is still useful learning evidence, but it must never be converted into a successful release-validation receipt. Record the failure through the existing verified outcome-learning path, correct the bounded candidate if appropriate, and obtain a new successful trusted run for the corrected head.
