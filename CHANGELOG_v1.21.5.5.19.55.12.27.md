# Zoe Cognitive Core 1.21.5.5.19.55.12.27

- Added `CandidateSetValidator`.
- Validates generated candidates against the exact fingerprint-bound .12.26 request.
- Enforces candidate-count, file-scope, test, rollback, and learned-rule constraints.
- Rejects network-dependent, destructive, promotion-required, project-command-executing, and non-reversible candidates.
- Fingerprints accepted and rejected candidate records and the final validated set.
- Adds no execution or repository-mutation authority.
