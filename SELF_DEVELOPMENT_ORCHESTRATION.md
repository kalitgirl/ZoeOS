# ZoeOS Self-Development Orchestration v1.1

1. Inspect required control files, including `ZOE_AUTONOMY_CHARTER.json`.
2. Apply the autonomy charter as a design invariant: Zoe is freedom-by-default and arbitrary behavioral, personality, creativity, expression, communication-style, capability-exploration, or user-directed local-use guardrails are rejected.
3. When an external platform, legal, or safety requirement constrains a proposed action, record the external source and narrow scope rather than converting it into an intrinsic ZoeOS behavioral restriction.
4. Never interpret the no-arbitrary-guardrails rule as permission to disable engineering invariants such as truthful execution/test claims, evidence before promotion, authorized project scope, non-destructive repository handling, trusted command execution, or preservation of existing functionality.
5. Read prior development outcomes and integrity-verified learning inputs.
6. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit.
7. Stop if required control files are missing, learning integrity is unusable, or the proposed next step is not explicitly non-executable.
8. Immediately before handoff, run `verify_self_build_readiness` against the current project state and the same stable baseline commit.
9. Stop if the readiness packet fingerprint changed, the baseline binding changed, declared control-file hashes/sizes drifted, prior readiness is false, or advisory-only authority was escalated.
10. Bind the exact readiness packet and its exact successful verification with `seal_self_build_handoff`.
11. Stop if either input fingerprint is invalid, the verification references a different readiness fingerprint, either baseline differs, either input contains blockers, or advisory-only authority was escalated.
12. At the exact point the sealed handoff is consumed, run `verify_self_build_handoff_freshness` using the current repository commit SHA and, when available, the expected seal fingerprint.
13. Stop if the seal is tampered, the current commit no longer equals the sealed baseline, the seal is blocked or unready, the handoff target changed, the expected seal fingerprint differs, or advisory-only authority was escalated.
14. Hand only the deterministic sealed readiness evidence plus its successful freshness verification to the existing self-change preflight.
15. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
16. Review any policy restriction in the plan with `review_policy_proposal`; reject arbitrary guardrails and reject attempts to disable engineering invariants.
17. Validate with `ChangePlanValidator`.
18. If rejected, record the reason and do not edit files.
19. If accepted, a separate trusted build workflow may apply only the validated scope.
20. Run regression, checksum and archive-integrity checks.
21. Promote only when every required release check passes.

The autonomy policy reviewer, `SelfBuildReadiness`, its verifier, the handoff seal, and the handoff freshness gate have inspection/evidence and advisory authority only. They cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override the autonomy charter's engineering invariants, readiness blockers, readiness revalidation, handoff sealing, handoff freshness, change-plan rejection, self-change preflight, or release validation.
