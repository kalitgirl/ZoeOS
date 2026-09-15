# Version-Pin Drift Inspection

Before a compatible versioned-skill upgrade is treated as ready, run `scan_version_pin_drift(project_root)` after the normal versioned-skill compatibility validator.

The scanner statically parses Python tests and reports exact `project_version == "x.y"` assertions below the active version as stale blockers. It intentionally does not flag minimum-compatible assertions such as `>=`. Source is parsed only: the scanner does not import or execute scanned tests and cannot edit them.

A parse error is a blocker because silently skipping unreadable test source would make the evidence incomplete. The result is deterministic, SHA-256 fingerprinted, and advisory-only.
