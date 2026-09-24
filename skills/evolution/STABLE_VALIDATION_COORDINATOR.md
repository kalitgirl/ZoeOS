# StableStepValidationCoordinator

`StableStepValidationCoordinator` is the bounded execution bridge after `StableStepOrchestrator`.

It accepts only a handoff that still passes `StableStepOrchestrator.verify_current()`. It converts direct `python tests/smoke_test_v*.py` entries from the stable artifact's validation plan into trusted-test paths for the existing `zoeos_integration.validation_execution` executor. Unit-test discovery, the repository-wide smoke loop, and packaged-candidate GitHub validation remain explicit external gates.

## Owner confirmation

`prepare_request()` produces a deterministic request fingerprint. The host/session layer is responsible for authenticating the owner. `execute_confirmed()` requires the exact request fingerprint and a non-empty owner-session identifier before it delegates bounded smoke tests. The coordinator does not itself prove identity and must not be treated as an authentication boundary.

## Evidence

After bounded tests execute, the coordinator verifies the returned receipt against the exact source revision, stable handoff fingerprint, candidate artifact digest, and test paths. It emits fingerprinted evidence containing the verified receipt summary and any still-pending external gates.

A passed bounded receipt is not a complete release validation when external gates remain. The included learning hook stays ineligible while any external gate is pending, and this component never writes to the Evolution Journal.

## Fail-closed rules

The coordinator rejects stale handoffs, altered request fingerprints, validation-plan drift, unknown command-like validation entries, missing owner confirmation, receipt-verification failure, and malformed source/artifact fingerprints. It never forwards arbitrary command strings to a shell or subprocess runner.

## Authority boundary

The only new capability is conditional delegation to the existing bounded trusted-test executor after exact owner confirmation. This component grants no source-editing, arbitrary-command, self-approval, learning-write, commit, push, merge, deployment, or promotion authority.
