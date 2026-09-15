# Safe-step development package — v0.31.0

This is the first integrated preparation milestone on the v0.50 programme, not the final v0.50 release. It connects the existing fresh proposal, stable baseline/readiness evidence, independent readiness verification, handoff seal/freshness, project-aware ChangePlan, change-impact seal, and snapshot-bound preflight.

## Use from a trusted local build workflow

```python
from zoeos_integration.safe_step_orchestrator import (
    prepare_safe_step, verify_safe_step_package,
)

package = prepare_safe_step(
    project_root,
    repository_commit_sha=actual_commit_sha,
    touched_files=["zoeos_integration/change_plan.py"],
)
# Store this outside the mutable handoff supplied by a model or caller.
approved_fingerprint = package["fingerprint_sha256"]
check = verify_safe_step_package(
    project_root, package,
    current_repository_commit_sha=actual_current_commit_sha,
    expected_fingerprint_sha256=approved_fingerprint,
)
```

The returned package contains the precise advisory recommendation, explicit scope, automatically selected existing test files, required smoke/compile checks, deterministic evidence, success criteria and non-automatic rollback guidance. No tests run and no files change. The command-line interface prints the same JSON (`python -m zoeos_integration.safe_step_orchestrator --help`). It intentionally has no execute, push or promote option.

## Trust and failure rules

The trusted workflow supplies the real commit SHA; the module does not query Git or claim to authenticate a caller-supplied SHA. Keep a workspace exclusive while preparing and revalidating. A digest establishes integrity against the retained digest, not authorship or trust by itself. Run real tests on the changed candidate and obtain fresh validation receipts before any release.

Paths are confined to the project and reject traversal, ambiguous separators, hidden/secret paths and symlink components. Additional tests must exist as regular Python files under `tests/`. Future source files may be absent at preparation, but their unexpected appearance invalidates the prior package. Both source bytes and test bytes are snapshotted; a test-name-only match is insufficient on reuse.

A package with blockers is never upgraded by revalidation. Rebuild it after addressing the cause. Corrupt execution/preflight learning blocks this orchestration path without rewriting or deleting the history. Scope remains bounded by the existing ChangePlan and snapshot guard policies. The orchestrator does not relax those policies for README, workflow, UI, voice, or arbitrary repository edits.

## Regression coverage

`tests/smoke_test_v0310_safe_step_orchestrator.py` exercises actual existing components, not replacements for their validators: end-to-end preparation, deterministic JSON round trips, impact-derived tests, source/test/policy/planner/commit drift, deletion and creation drift, independently anchored fingerprint checks, tampering and authority claims, blocked scope, path and symlink rejection, corrupt learning, and absence of source writes or command execution.

## Continuing toward v0.50

`ROAD_TO_0_50.json` records the remaining work and acceptance criteria. The next capability backlog entry is persistent verified development sessions. Model quality, production voice availability, target-device rendering, and final integration must be demonstrated separately. This module is not an autonomous coding model and a prepared package is not an executed change.
