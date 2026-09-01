# Verified Stable Baseline Resolver

ZoeOS must distinguish two facts before preparing a self-development step: the newest packaged stable artifact whose checksum can be verified, and the current repository HEAD that may contain newer verified fixes not yet represented by a stable artifact.

Use `zoeos_integration.stable_baseline.resolve_verified_stable_baseline` to inspect `releases/vMAJOR.MINOR.PATCH/` directories. A stable-shaped candidate is valid only when the version-matched `ZoeOS_vMAJOR.MINOR.PATCH_stable_step.json` and `SHA256SUMS.txt` are both present, the checksum entry uniquely names that artifact, the SHA-256 matches the artifact bytes, the artifact uses `zoeos.stable-step.v1`, and its internal version exactly matches the release directory.

If a stable-shaped candidate newer than the newest verified stable artifact is malformed or tampered, fail closed rather than silently falling back and pretending the older artifact is still the newest trustworthy release. Older malformed historical candidates may be reported as legacy evidence but cannot displace a newer verified stable artifact.

Repository HEAD is optional trusted evidence supplied by the caller. The resolver never discovers it by running Git, never executes project code, and never edits, stages, pushes, merges, or promotes anything. A newer repository HEAD does not become a stable release merely because it exists or has passed CI. Verified intervening work must be carried forward and reviewed when preparing the next stable step, not silently discarded by resetting to the last packaged artifact.
