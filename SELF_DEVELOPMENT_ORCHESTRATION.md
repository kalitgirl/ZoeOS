# ZoeOS Self-Development Orchestration v0.9

1. Inspect required control files.
2. Read prior development outcomes and integrity-verified learning inputs.
3. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit.
4. Stop if required control files are missing, learning integrity is unusable, or the proposed next step is not explicitly non-executable.
5. Immediately before handoff, run `verify_self_build_readiness` against the current project state and the same stable baseline commit.
6. Stop if the readiness packet fingerprint changed, the baseline binding changed, declared control-file hashes/sizes drifted, prior readiness is false, or advisory-only authority was escalated.
7. Bind the exact readiness packet and its exact successful verification with `seal_self_build_handoff`.
8. Stop if either input fingerprint is invalid, the verification references a different readiness fingerprint, either baseline differs, either input contains blockers, or advisory-only authority was escalated.
9. Hand only the deterministic sealed readiness evidence to the existing self-change preflight.
10. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
11. Validate with `ChangePlanValidator`.
12. If rejected, record the reason and do not edit files.
13. If accepted, a separate trusted build workflow may apply only the validated scope.
14. Run regression, checksum and archive-integrity checks.
15. Promote only when every required release check passes.

`SelfBuildReadiness`, its verifier, and the handoff seal have inspection/evidence and advisory authority only. They cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override readiness blockers, readiness revalidation, handoff sealing, change-plan rejection, self-change preflight, or release validation.
