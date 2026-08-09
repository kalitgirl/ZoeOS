# ZoeOS Self-Development Orchestration v0.6

1. Inspect required control files.
2. Read prior development outcomes.
3. Generate one bounded advisory next-step proposal.
4. Convert it into a dry-run `ChangePlan`.
5. Validate with `ChangePlanValidator`.
6. If rejected, record the reason and do not edit files.
7. If accepted, a separate trusted build workflow may apply only the validated scope.
8. Run regression, checksum and archive-integrity checks.
9. Promote only when every required release check passes.

Learning can influence planning. It cannot override change-plan rejection or release validation.
