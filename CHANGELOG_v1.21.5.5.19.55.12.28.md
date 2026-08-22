# Zoe Cognitive Core 1.21.5.5.19.55.12.28

- Added `SafeCandidateSelector`.
- Selects one deterministic lowest-risk candidate from the verified .12.27 candidate set.
- Re-verifies the candidate-set fingerprint and every accepted/rejected candidate fingerprint.
- Prefers the smallest reversible file/test scope with deterministic tie-breaking.
- Rejects tampered candidate sets, non-reversible accepted candidates, and tampered selection decisions.
- Adds no execution or repository-mutation authority.
