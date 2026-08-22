# Safe Candidate Selection Policy v1.21.5.5.19.55.12.28

Select only from a fingerprint-valid CandidateSetValidator result. Re-verify every candidate fingerprint, require accepted candidates to remain reversible and blocker-free, and choose the lowest deterministic bounded-risk candidate using file scope, test scope, rule coverage, and deterministic tie-breaking. Emit selection-only output with no execution, repository mutation, network, push, merge, release, or promotion authority.
