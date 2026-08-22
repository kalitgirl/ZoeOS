# Zoe Cognitive Core 1.21.5.5.19.55.12.40

- Added `InspectionCheckpointFreshnessGuard`.
- Closes a stale-state gap in cycle resume: the current project snapshot must now exactly match the stage-one inspection checkpoint result.
- Detects project changes after inspection even when the new project state is itself clean and fingerprint-valid.
- Requires `inspect_project_state` to be unique stage one and rejects later-stage resume without a valid inspection checkpoint.
- Forces a fresh inspection cycle after HEAD or file-state drift.
- Adds no execution or repository-mutation authority.
