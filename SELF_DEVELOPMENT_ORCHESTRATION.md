# ZoeOS Self-Development Orchestration v1.6

1. Inspect required control files, including `ZOE_AUTONOMY_CHARTER.json`, verified-outcome learning controls, versioned-skill compatibility controls, version-pin drift controls, and self-build readiness controls.
2. Apply the autonomy charter as a design invariant: Zoe is freedom-by-default and arbitrary behavioral, personality, creativity, expression, communication-style, capability-exploration, or user-directed local-use guardrails are rejected.
3. Validate the autonomy charter and bind its deterministic semantic fingerprint into `SelfBuildReadiness`; stop if the charter is missing or invalid.
4. Before treating a versioned sub-skill upgrade as stable, validate its active `CURRENT.json` pointer against the ZoeOS system manifest, selected release directory, archive evidence, and versioned entrypoint.
5. Before proposing or accepting a compatible versioned-skill upgrade, statically scan historical Python tests for stale exact version pins. Parse source only; do not import or execute scanned tests during this inspection step.
6. Treat historical version assertions according to ownership: tests that only own a backward-compatible capability contract may assert an explicit minimum compatible version, while a current versioned-module validation must assert the exact active pointer. Never leave an obsolete exact pin that blocks a verified compatible upgrade.
7. Stop compatible-upgrade planning when the drift scan finds an exact historical pin below the active version or cannot parse a scanned test. The scanner may report evidence but must never rewrite tests automatically.
8. Stop if a versioned module falls below its declared compatibility floor, the active pointer and system manifest disagree, the release path drifts from the selected version, archive evidence is malformed or missing, package parts are absent, or the entrypoint names another version.
9. Verify the integrity of the verified-outcome journal before consuming any development-outcome learning. Ignore no corruption: a corrupt journal blocks that learning input rather than being silently trusted.
10. Read only integrity-verified development outcome signals plus existing integrity-verified learning inputs. Let verified successes and failures influence candidate ranking only as advisory evidence.
11. When an external platform, legal, or safety requirement constrains a proposed action, record the external source and narrow scope rather than converting it into an intrinsic ZoeOS behavioral restriction.
12. Never interpret the no-arbitrary-guardrails rule or learned outcome signals as permission to disable engineering invariants such as truthful execution or test claims, evidence before promotion, authorized project scope, non-destructive repository handling, trusted command execution, or preservation of existing functionality.
13. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit. When versioned-skill compatibility or version-pin drift controls are declared by the current self-inspection contract, bind their deterministic evidence and fingerprints into the readiness packet itself.
14. Stop before self-change preflight if required control files are missing, learning integrity is unusable, the autonomy charter is missing or invalid, versioned-skill compatibility is invalid, the readiness-bound version-pin drift evidence contains blockers, or the proposed next step is not explicitly non-executable. A compatibility or drift failure must be represented as a readiness blocker rather than remaining only in prose orchestration.
15. Preserve legacy generic readiness fixtures and workspaces that do not declare versioned-skill controls. Do not invent a versioned module requirement where the current inspection contract has not declared one.
16. Immediately before handoff, run `verify_self_build_readiness` against the current project state and the same stable baseline commit.
17. Revalidate the autonomy charter at handoff and require its semantic evidence to exactly match the readiness-bound evidence.
18. Stop if the readiness packet fingerprint changed, baseline binding changed, declared control-file hashes or sizes drifted, autonomy evidence drifted, prior readiness is false, or advisory-only authority was escalated.
19. Bind the exact readiness packet and its exact successful verification with `seal_self_build_handoff`.
20. Stop if either input fingerprint is invalid, the verification references a different readiness fingerprint, either baseline differs, either input contains blockers, or advisory-only authority was escalated.
21. At the exact point the sealed handoff is consumed, run `verify_self_build_handoff_freshness` using the current repository commit SHA and, when available, the expected seal fingerprint.
22. Stop if the seal is tampered, the current commit no longer equals the sealed baseline, the seal is blocked or unready, the handoff target changed, the expected seal fingerprint differs, or advisory-only authority was escalated.
23. Hand only the deterministic sealed readiness evidence plus its successful freshness verification to the existing self-change preflight.
24. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
25. Review any policy restriction in the plan with `review_policy_proposal`; reject arbitrary guardrails and reject attempts to disable engineering invariants.
26. Validate with `ChangePlanValidator`.
27. If rejected, record the verified failed outcome with explicit failure reasons and do not edit files.
28. If accepted, a separate trusted build workflow may apply only the validated scope.
29. Run regression, checksum and archive-integrity checks, including exact current-pointer validation, version-pin drift inspection, and readiness evidence binding for versioned sub-skills.
30. After the trusted workflow reaches a terminal result, create deterministic development-outcome evidence. A success must include successful validation and autonomy-policy allow evidence; a failure must include explicit failure reasons and rollback state.
31. Append only fingerprint-valid outcome evidence to the hash-chained verified-outcome journal. Tampered evidence or journal corruption must fail closed.
32. Promote only when every required release check passes.

The version-pin drift scanner, versioned-skill compatibility validator, readiness-bound versioned-skill evidence, autonomy policy reviewer, verified-outcome journal and learning signals, `SelfBuildReadiness`, its verifier, the handoff seal, and the handoff freshness gate have inspection, evidence, and advisory authority only. They cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override the autonomy charter's engineering invariants, readiness-bound version-pin drift blockers, versioned-skill compatibility failures, autonomy readiness binding, readiness blockers, readiness revalidation, handoff sealing, handoff freshness, change-plan rejection, self-change preflight, or release validation.
