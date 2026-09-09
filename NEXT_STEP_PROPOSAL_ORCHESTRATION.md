# Fresh next-step proposal orchestration

Use this component only to materialize the current advisory `NextStepPlanner` result into `NEXT_STEP_PROPOSAL.json`.

1. Inspect the current project through `NextStepPlanner.propose()` and build deterministic planner evidence.
2. Build the proposal artifact from that exact result. Bind both the planner-evidence fingerprint and the proposal-policy fingerprint.
3. Materialize only the root-local output declared by `NEXT_STEP_PROPOSAL_POLICY.json` using the narrow writer in `zoeos_integration.next_step_proposal`.
4. Recompute and verify the proposal immediately before reuse. Reject it if planner evidence, backlog completion state, learning evidence, selected recommendation, or policy evidence has drifted.
5. Treat the proposal as advisory. Convert the selected proposal into a bounded `ChangePlan`, validate change-impact coverage, and pass the normal readiness/preflight gates before any trusted execution workflow acts on it.
6. Record failed freshness checks as learning evidence through the existing verified learning paths rather than weakening validation to make stale evidence pass.

The proposal materializer does not execute project commands, edit project source files, stage or push changes, merge, or promote releases. Its only write capability is replacing the declared proposal artifact with freshly computed advisory JSON.
