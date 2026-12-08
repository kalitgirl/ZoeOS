# ZoeEvolution RC31 — retained experiment comparisons

RC31 stores summaries of recomputed RC30 paired-case comparisons in the
existing private Memory store. This is deliberately separate from the
verified-development-outcome journal and its ranking/approval mechanisms.
Supplied results are not independently attested.

Each record binds the exact protocol, suite, baseline and candidate result
digests, distinct revisions, experiment ID, comparison state, case totals
and local recording time. The original protocol and result files must be
retained separately for reproducibility; stored summaries are not a signed
audit trail. Recording requires the original three inputs and expected
protocol digest, not an externally supplied conclusion.

History holds at most 128 records for 180 days from local recording time.
An identical protocol and result replay does not refresh or count again.
Conflicting results for an existing protocol are rejected; deliberate new
attempts require distinct protocol bytes. After expiry or full memory clear
the deduplication history no longer exists. Reads do not reinforce records.
The existing atomic memory write/rollback mechanism is reused. This is
not multi-process safe; stop the runtime using the same directory before
using the CLI. The private memory format is not encrypted.

From a trusted local shell with an existing private memory directory:

    python -m zoeos_integration.experiment_history --memory-dir /path/to/memory record --protocol protocol.json --baseline baseline.json --candidate candidate.json --protocol-sha256 EXPECTED_DIGEST

    python -m zoeos_integration.experiment_history --memory-dir /path/to/memory report

The report accepts optional --suite, --baseline and --candidate filters.
When all three are supplied, a previous regression or unmet threshold for
that exact suite/baseline/candidate combination raises a repeat_warning.
Incomplete comparisons remain separate. A later favourable report does not
erase an older failure. This is an advisory warning, not an automatic veto,
generalisation across revisions, or adjustment to the existing planner.
No verified outcome, promotion or execution authority is generated.
Full Memory clear also removes this separate collection.

## Executed local validation

Copied the RC30 staged fixture to /mnt/data/zoe_rc31. All ten new
history tests passed, covering persistence, replay, conflicting replay,
exact repeat-warning scope, incomplete comparisons, expiry, clearing,
write failure, schema validation, detached reports and capacity.
After adding the CLI, reran the entire selected fixture: 264 Python and
45 JavaScript tests passed (309 total). A subprocess CLI smoke test
recorded and reopened a synthetic comparison and confirmed no promotion
authority. No actual model improvement is established.

Exact tested Git blobs:
- experiment_history.py: 12ef2d122ad3ad74476d59b4cacd64c7126fd1af
- conversation_memory.py: 6b2ed93a1b2ac15f3b44583841144e5141ed3649
- test_experiment_history.py: 7610bc865f1a0a45a9cb341faf40c490f1216a75

Commands:
    python -m unittest discover -s tests -p 'test_*.py'
    node --test tests/*.test.js

The selected fixture is not a full repository checkout and retains
earlier mocks and synthetic audio. No full runtime validation,
independent measurements, new paid calls, dependency, merge or deployment.
