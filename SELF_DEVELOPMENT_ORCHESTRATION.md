# ZoeOS Self-Development Orchestration v1.0

1. Inspect required control files.
2. Read prior development outcomes and integrity-verified learning inputs.
3. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit.
4. Stop if required control files are missing, learning integrity is unusable, or the proposed next step is not explicitly non-executable.
5. Immediately before handoff, run `verify_self_build_readiness` against the current project state and the same stable baseline commit.
6. Stop if the readiness packet fingerprint changed, the baseline binding changed, declared control-file hashes/sizes drifted, prior readiness is false, or advisory-only authority was escalated.
7. Bind the exact readiness packet and its exact successful verification with `seal_self_build_handoff`.
8. Stop if either input fingerprint is invalid, the verification references a different readiness fingerprint, either baseline differs, either input contains blockers, or advisory-only authority was escalated.
9. At the exact point the sealed handoff is consumed, run `verify_self_build_handoff_freshness` using the current repository commit SHA and, when available, the expected seal fingerprint.
10. Stop if the seal is tampered, the current commit no longer equals the sealed baseline, the seal is blocked or unready, the handoff target changed, the expected seal fingerprint differs, or advisory-only authority was escalated.
11. Hand only the deterministic sealed readiness evidence plus its successful freshness verification to the existing self-change preflight.
12. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
13. Validate with `ChangePlanValidator`.
14. If rejected, record the reason and do not edit files.
15. If accepted, a separate trusted build workflow may apply only the validated scope.
16. Run regression, checksum and archive-integrity checks.
17. Promote only when every required release check passes.

`SelfBuildReadiness`, its verifier, the handoff seal, and the handoff freshness gate have inspection/evidence and advisory authority only. They cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override readiness blockers, readiness revalidation, handoff sealing, handoff freshness, change-plan rejection, self-change preflight, or release validation.
