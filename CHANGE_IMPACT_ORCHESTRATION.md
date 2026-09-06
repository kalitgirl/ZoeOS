# Change-Impact Required-Test Orchestration v1.0

Use this sequence when ZoeOS prepares a bounded dry-run self-change plan.

1. Resolve and verify the current stable baseline before proposing edits, using the existing stable-baseline and lineage controls.
2. Build the proposed `ChangePlan` without executing its commands or editing any file as a consequence of plan acceptance.
3. For the live ZoeOS project, construct the validator with `ChangePlanValidator.from_project(project_root)` rather than the legacy policy-agnostic constructor.
4. The project-aware constructor must load and validate `CHANGE_IMPACT_POLICY.json` before evaluating the plan. A missing, unreadable, malformed, duplicate-rule, unsafe-path, or authority-escalated policy blocks the handoff.
5. Normalize every declared required-test path. In project-aware mode it must point to an existing Python file under `tests/`; path traversal, absolute paths, non-test paths, and missing test files are blockers.
6. Evaluate every proposed touched file against the deterministic change-impact rules. Union all tests required by every matching rule.
7. Reject the plan when any impact-required test is absent from `ChangePlan.required_tests`, or when a file covered by `coverage_required_globs` has no matching rule.
8. Preserve the legacy `ChangePlanValidator()` constructor for historical fixtures and workspaces that do not opt into the ZoeOS project policy. Do not retroactively invent project requirements inside old isolated tests.
9. Treat accepted impact evidence as advisory validation only. It may justify handing the bounded plan to the existing trusted build/preflight workflow, but it may not execute commands, edit files, stage, push, merge, or promote anything.
10. Run the declared relevant tests plus the normal ZoeOS regression/integrity suite. A test name in a plan is not proof that the test actually ran or passed.
11. Record failed impact validation as a bounded self-development failure signal. The learning effect is to improve future test selection, not to weaken the policy or remove unrelated regression coverage.
12. Package and promote only after the exact implementation candidate and then the exact packaged release head pass the existing trusted repository validation workflow.

The intended invariant is simple: **a self-change cannot become more credible merely by naming an arbitrary test. The declared tests must cover the component the plan proposes to change, and actual execution success is still proved separately.**
