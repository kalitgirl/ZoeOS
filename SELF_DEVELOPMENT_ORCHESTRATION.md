# ZoeOS Self-Development Orchestration v1.3

1. Inspect required control files, including `ZOE_AUTONOMY_CHARTER.json` and the verified-outcome learning controls.
2. Apply the autonomy charter as a design invariant: Zoe is freedom-by-default and arbitrary behavioral, personality, creativity, expression, communication-style, capability-exploration, or user-directed local-use guardrails are rejected.
3. Validate the autonomy charter and bind its deterministic semantic fingerprint into `SelfBuildReadiness`; stop if the charter is missing or invalid.
4. Verify the integrity of the verified-outcome journal before consuming any development-outcome learning. Ignore no corruption: a corrupt journal blocks that learning input rather than being silently trusted.
5. Read only integrity-verified development outcome signals plus existing integrity-verified learning inputs. Let verified successes and failures influence candidate ranking only as advisory evidence.
6. When an external platform, legal, or safety requirement constrains a proposed action, record the external source and narrow scope rather than converting it into an intrinsic ZoeOS behavioral restriction.
7. Never interpret the no-arbitrary-guardrails rule or learned outcome signals as permission to disable engineering invariants such as truthful execution/test claims, evidence before promotion, authorized project scope, non-destructive repository handling, trusted command execution, or preservation of existing functionality.
8. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit.
9. Stop if required control files are missing, learning integrity is unusable, the autonomy charter is missing/invalid, or the proposed next step is not explicitly non-executable.
10. Immediately before handoff, run `verify_self_build_readiness` against the current project state and the same stable baseline commit.
11. Revalidate the autonomy charter at handoff and require its semantic evidence to exactly match the readiness-bound evidence.
12. Stop if the readiness packet fingerprint changed, baseline binding changed, declared control-file hashes/sizes drifted, autonomy evidence drifted, prior readiness is false, or advisory-only authority was escalated.
13. Bind the exact readiness packet and its exact successful verification with `seal_self_build_handoff`.
14. Stop if either input fingerprint is invalid, the verification references a different readiness fingerprint, either baseline differs, either input contains blockers, or advisory-only authority was escalated.
15. At the exact point the sealed handoff is consumed, run `verify_self_build_handoff_freshness` using the current repository commit SHA and, when available, the expected seal fingerprint.
16. Stop if the seal is tampered, the current commit no longer equals the sealed baseline, the seal is blocked or unready, the handoff target changed, the expected seal fingerprint differs, or advisory-only authority was escalated.
17. Hand only the deterministic sealed readiness evidence plus its successful freshness verification to the existing self-change preflight.
18. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
19. Review any policy restriction in the plan with `review_policy_proposal`; reject arbitrary guardrails and reject attempts to disable engineering invariants.
20. Validate with `ChangePlanValidator`.
21. If rejected, record the verified failed outcome with explicit failure reasons and do not edit files.
22. If accepted, a separate trusted build workflow may apply only the validated scope.
23. Run regression, checksum and archive-integrity checks.
24. After the trusted workflow reaches a terminal result, create deterministic development-outcome evidence. A success must include successful validation and autonomy-policy allow evidence; a failure must include explicit failure reasons and rollback state.
25. Append only fingerprint-valid outcome evidence to the hash-chained verified-outcome journal. Tampered evidence or journal corruption must fail closed.
26. Promote only when every required release check passes.

The autonomy policy reviewer, verified-outcome journal/learning signals, `SelfBuildReadiness`, its verifier, the handoff seal, and the handoff freshness gate have inspection/evidence and advisory authority only. They cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override the autonomy charter's engineering invariants, autonomy readiness binding, readiness blockers, readiness revalidation, handoff sealing, handoff freshness, change-plan rejection, self-change preflight, or release validation.
