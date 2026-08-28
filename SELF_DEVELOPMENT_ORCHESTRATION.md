# ZoeOS Self-Development Orchestration v1.2

1. Inspect required control files, including `ZOE_AUTONOMY_CHARTER.json`.
2. Apply the autonomy charter as a design invariant: Zoe is freedom-by-default and arbitrary behavioral, personality, creativity, expression, communication-style, capability-exploration, or user-directed local-use guardrails are rejected.
3. Validate the autonomy charter and bind its deterministic semantic fingerprint into `SelfBuildReadiness`; stop if the charter is missing or invalid.
4. When an external platform, legal, or safety requirement constrains a proposed action, record the external source and narrow scope rather than converting it into an intrinsic ZoeOS behavioral restriction.
5. Never interpret the no-arbitrary-guardrails rule as permission to disable engineering invariants such as truthful execution/test claims, evidence before promotion, authorized project scope, non-destructive repository handling, trusted command execution, or preservation of existing functionality.
6. Read prior development outcomes and integrity-verified learning inputs.
7. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit.
8. Stop if required control files are missing, learning integrity is unusable, the autonomy charter is missing/invalid, or the proposed next step is not explicitly non-executable.
9. Immediately before handoff, run `verify_self_build_readiness` against the current project state and the same stable baseline commit.
10. Revalidate the autonomy charter at handoff and require its semantic evidence to exactly match the readiness-bound evidence.
11. Stop if the readiness packet fingerprint changed, baseline binding changed, declared control-file hashes/sizes drifted, autonomy evidence drifted, prior readiness is false, or advisory-only authority was escalated.
12. Bind the exact readiness packet and its exact successful verification with `seal_self_build_handoff`.
13. Stop if either input fingerprint is invalid, the verification references a different readiness fingerprint, either baseline differs, either input contains blockers, or advisory-only authority was escalated.
14. At the exact point the sealed handoff is consumed, run `verify_self_build_handoff_freshness` using the current repository commit SHA and, when available, the expected seal fingerprint.
15. Stop if the seal is tampered, the current commit no longer equals the sealed baseline, the seal is blocked or unready, the handoff target changed, the expected seal fingerprint differs, or advisory-only authority was escalated.
16. Hand only the deterministic sealed readiness evidence plus its successful freshness verification to the existing self-change preflight.
17. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
18. Review any policy restriction in the plan with `review_policy_proposal`; reject arbitrary guardrails and reject attempts to disable engineering invariants.
19. Validate with `ChangePlanValidator`.
20. If rejected, record the reason and do not edit files.
21. If accepted, a separate trusted build workflow may apply only the validated scope.
22. Run regression, checksum and archive-integrity checks.
23. Promote only when every required release check passes.

The autonomy policy reviewer, `SelfBuildReadiness`, its verifier, the handoff seal, and the handoff freshness gate have inspection/evidence and advisory authority only. They cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override the autonomy charter's engineering invariants, autonomy readiness binding, readiness blockers, readiness revalidation, handoff sealing, handoff freshness, change-plan rejection, self-change preflight, or release validation.
