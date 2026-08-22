# Zoe Cognitive Core 1.21.5.5.19.55.12.35

- Added `SelfImprovementCyclePlanner`.
- Converts verified .12.34 executor-outcome learning into a reusable nine-stage safe-improvement cycle.
- Encodes inspection, candidate preparation/validation/selection, snapshot binding, planning, preflight, executor-request preparation, and verified-outcome learning.
- Forces every cycle to begin with fresh project inspection and stop on failed validation.
- Rejects tampered learning summaries, duplicate source fingerprints, and tampered cycle plans.
- Adds no execution or repository-mutation authority.
