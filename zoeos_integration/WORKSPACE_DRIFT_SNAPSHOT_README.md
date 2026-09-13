# Workspace Drift Snapshot

`zoeos_integration.workspace_drift_snapshot` gives ZoeOS a read-only preflight between a verified stable release and the next self-build candidate.

The component first uses the existing stable-baseline resolver. It then reads only the `implementation_files_sha256` bindings already sealed inside that verified stable artifact and compares those files with the current workspace byte-for-byte. It never runs Git, shells, project commands, tests, installers, or repository code as part of inspection.

A clean snapshot returns `next_safe_action=prepare_narrow_candidate`. Missing or digest-mismatched stable-bound files return `state=drift_detected` and `next_safe_action=review_workspace_drift_before_candidate`. Canonical path validation and symlink-chain rejection keep artifact-controlled paths inside the project root.

The deterministic snapshot contains a workspace fingerprint plus bounded success/failure evidence. Future orchestration can retain that evidence so a failed step teaches ZoeOS which stable-bound file changed and why preparation stopped, while a successful step records the exact baseline and workspace fingerprints that were clean.

This component is advisory only. It grants no command execution, source editing, staging, pushing, merging, or release-promotion authority.

Maintenance release: `v0.94.0-p1`. This append-only package intentionally lives outside the numeric stable-line resolver so the immutable v0.94.0 artifact and its checksum-bound regression test remain untouched.
