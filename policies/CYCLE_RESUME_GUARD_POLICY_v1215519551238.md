# Cycle Resume Guard Policy v1.21.5.5.19.55.12.38

Resume a ZoeOS improvement cycle only from a fingerprint-valid and semantically consistent checkpoint ledger plus a fingerprint-valid clean project snapshot. Checkpoint order must be contiguous, active next-stage state must exactly match completed-stage count, failures must stop the ledger immediately, and completion must represent every stage succeeding. Snapshot identity must include repository, branch, exact HEAD, deterministic file metadata, and disabled authority flags. Any inconsistency requires a fresh inspection cycle.
