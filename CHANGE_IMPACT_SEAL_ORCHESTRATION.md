# Change-Impact Evidence Seal Orchestration v1.0

1. After a project-aware `ChangePlanValidator.from_project(...)` accepts a dry-run plan, build `ChangeImpactEvidenceSeal` from the same touched files and declared tests.
2. Do not seal a change whose current impact evaluation has missing required tests or uncovered policy-required files.
3. Treat the seal as advisory evidence only. It cannot run tests, edit files, execute commands, stage/push changes, merge, or promote a release.
4. Immediately before the trusted build workflow consumes the accepted plan, call `verify_change_impact_seal(...)` with the current project root and the exact plan inputs.
5. Stop the handoff if the seal fingerprint is invalid, the local impact policy changed, the touched-file set changed, the declared-test set changed, current impact coverage is invalid, or recomputed evidence differs from the sealed evidence.
6. A successful seal verification proves only that the accepted test-coverage decision is still current. Actual test execution, runtime validation, release checksums, and promotion evidence remain separate requirements.
7. Record failed seal verification as bounded self-development feedback so a future plan can be rebuilt from current policy instead of weakening the coverage rule.
