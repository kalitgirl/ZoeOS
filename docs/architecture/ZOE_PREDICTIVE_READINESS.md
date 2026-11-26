# ZoeSpeech RC9 / ZoeEvolution — predictive readiness

A read-only preflight combines the existing target skill's binding,
permissions, health and orchestrator readiness checks with the integrity-
checked RC6 experience summary. It does not invoke the skill executor.
Current blockers always take precedence over historical success. An
unconnected executor or unavailable readiness check is reported as blocked.
Existing execution-time preflight remains authoritative and unchanged.

Owner-session-only interfaces:

- ChatBox: /preflight animation (replace animation with a registered skill ID)
- GET /api/cognitive/preflight?skill=animation

The report distinguishes current blockers, insufficient historical evidence,
recurring historical obstacles and no observed recurring obstacles.
It includes suggested checks for dependencies, connectivity, permissions,
health, timeout and other recorded issues. Historical pending receipts
prompt an actual job-status check, never automatic resubmission.
Permission and dependency strings are reduced to categories. No additional
permission, fallback execution, repository edit or deployment is authorized.

The last 30 days of closed outcomes provide a descriptive failed-or-blocked
fraction and Wilson 95% interval when there are at least ten distinct
closed attempts. Pending outcomes are excluded. A clean history does not
guarantee future success. The fraction is not a calibrated prediction.
For now, any ignored/conflicting receipt or truncated history disables
the history-derived estimate entirely; this is conservative and may
also suppress useful evidence when the ledger contains old or unrelated
ignored records. Live preflight still works when history is unavailable.
The dependency health set deliberately matches current execution behavior,
including its limitations. This is a diagnostic interface, not autonomous
multi-skill planning or automatic alternative execution.

## Validation

Executed locally: 9 tests passed, zero failures or skips. Git blobs
matched the locally tested files:

- predictive_readiness.py: 40095f2439ce7c60ba4934f8d7a3452968dd088b
- test_predictive_readiness.py: e22540b0bcc8c8863f8b0b229335850e0e128f60
- experience_memory.py: 8a175dd464c79e4462abdb4e2af8c88496f4caf4

Run: python -m unittest discover -s tests -p test_predictive_readiness.py -v

The tests use simulated history and a mocked orchestrator binding.
Live server/ChatBox authorization, real dependency checks and predictive
calibration are not verified. Full application regression and CI remain
outstanding. No new paid API or dependency. PR remains draft.
