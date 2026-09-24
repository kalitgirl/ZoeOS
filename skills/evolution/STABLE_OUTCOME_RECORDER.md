# Stable Outcome Recorder

`StableOutcomeRecorder` is the bounded learning bridge after owner-confirmed stable validation.

It accepts only a current verified stable-step handoff, a fingerprint-valid validation-evidence packet from `StableStepValidationCoordinator`, and a fingerprinted host attestation packet covering every still-pending external validation gate. For the packaged-candidate GitHub gate, the packet must include exact runtime-validation, source-snapshot, and SurfaceCorrect integration run identifiers bound to the same source revision and candidate artifact digest.

The recorder derives success or failure from those attestations. Callers cannot supply their own outcome. A successful record requires all pending gates and all three remote checks to report success; otherwise the recorded outcome is failure. Replays of the same verified event are idempotent through the existing Evolution Journal event identity.

Before writing, the recorder re-verifies the stable handoff, reconstructs the exact validation request, checks request/source/control-state/candidate bindings, checks owner-confirmation evidence, verifies the bounded-test receipt flag and fingerprint, verifies the complete external-attestation fingerprint, and confirms the Evolution Journal is currently valid. It rechecks journal validity after the bounded append.

Only compact scalar provenance is stored in the Evolution Journal: stable version, source revision, candidate digest, handoff/evidence/attestation fingerprints, and a fingerprint/count for failed gates. External evidence bodies and owner session identifiers are not copied into learning state.

## Authority boundary

This component may perform one bounded append to the configured Evolution Journal after all validation evidence passes its checks. It does not authenticate owner identity or GitHub itself; the trusted host remains responsible for supplying authentic session and CI attestations. It cannot edit source, execute commands, approve itself, stage/commit/push, merge, deploy, or promote a release.

## Reusable rules

1. Re-verify the current stable handoff before any learning write.
2. Reconstruct the exact validation request instead of trusting duplicated request fields.
3. Reject validation evidence whose fingerprint, source revision, candidate digest, bounded tests, receipt verification, or pending-gate plan does not match that request.
4. Require one exact result for every pending external gate; missing, duplicated, or unknown declarations fail closed.
5. Require runtime-validation, source-snapshot, and SurfaceCorrect integration attestations to bind to the exact source revision and candidate artifact digest.
6. Derive success/failure from verified gate state rather than caller intent.
7. Keep replay idempotent and preserve the Evolution Journal hash/confidence chain.
8. Store only bounded scalar provenance in learning state.
9. Treat the recorder as an integrity/orchestration component, not an owner-identity or CI-authentication authority.
10. Never let a learning record grant edit, execution, repository, merge, deployment, or promotion authority.
