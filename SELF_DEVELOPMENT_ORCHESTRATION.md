# ZoeOS Self-Development Orchestration v0.7

1. Inspect required control files.
2. Read prior development outcomes and integrity-verified learning inputs.
3. Build a deterministic `SelfBuildReadiness` packet bound to the explicit stable baseline commit.
4. Stop if required control files are missing, learning integrity is unusable, or the proposed next step is not explicitly non-executable.
5. Hand the advisory readiness packet to the existing self-change preflight.
6. Convert the bounded advisory next-step proposal into a dry-run `ChangePlan`.
7. Validate with `ChangePlanValidator`.
8. If rejected, record the reason and do not edit files.
9. If accepted, a separate trusted build workflow may apply only the validated scope.
10. Run regression, checksum and archive-integrity checks.
11. Promote only when every required release check passes.

`SelfBuildReadiness` has inspection and advisory authority only. It cannot execute commands, edit files, stage or push changes, merge branches, or promote releases. Learning can influence planning. It cannot override readiness blockers, change-plan rejection, self-change preflight, or release validation.
