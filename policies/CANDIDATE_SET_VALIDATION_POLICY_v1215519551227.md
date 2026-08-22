# Candidate Set Validation Policy v1.21.5.5.19.55.12.27

Validate candidate sets only against a fingerprint-valid CandidateGenerationRequest. Enforce the exact request cap, allowed files, required tests, rollback, and learned rules. Reject candidates that require network access, destructive work, promotion, project-command execution, or are not reversible. Emit a fingerprinted validation-only candidate set. This component grants no execution or repository-mutation authority.
