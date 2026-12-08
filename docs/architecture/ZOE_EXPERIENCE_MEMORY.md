# ZoeSpeech RC6 / ZoeMemory — experiential intelligence

Reuse ZoeEvolution's host execution-learning ledger, rather than maintaining
another task log. The owner-only GET /api/cognitive/experience endpoint
derives a per-skill report from integrity-checked receipts. It counts
distinct execution IDs for registered skills, checks coherent status flags
and timestamps, excludes conflicting terminal outcomes and does not count
pending jobs as success. Matching pending-to-terminal receipts can resolve
one attempt. A reported successful callback is not independent proof of
artifact quality. No new execution or automatic retry occurs.

The report covers 180 days; recurring issue and reported success hints
use the last 30 days and at least two distinct attempts per skill.
Aggregation examines the last 20,000 records and reports truncation.
Expired outcomes disappear from this derived view, not from the underlying
append-only ledger. The existing ledger reads the full file, so large-log
performance is not yet bounded end-to-end. Hash-chain verification detects
ordinary corruption but is not cryptographic proof of executor provenance.

Only allowlisted error/blocker categories and registered skill identifiers
are emitted; raw error strings, prompts and output payloads are excluded.
The optional ZOEOS_EXPERIENCE_MODEL_CONTEXT=1 setting passes up to 12
advisory signals into owner-authorised normal chat; default off. A
configured remote model provider can receive those aggregate diagnostics.
The existing older execution-learning context remains unchanged. Advice
must not grant permissions, change code/identity, bypass live readiness,
or claim present completion based on historical success. This implementation
does not automatically change skill selection or train model weights.

## Tests

Local Python unittest: 9 passed, 0 failed, 0 skipped.
Source Git blob 8a175dd464c79e4462abdb4e2af8c88496f4caf4 and test blob
078e533db749711244769f73dd3f55e84538c5ee match the locally executed files.

Run: python -m unittest discover -s tests -p test_experience_memory.py -v

The tests use simulated receipts, not the owner's real task history.
Full server authorization and model-context integration, real ledger
scale, asynchronous backend completion reporting, and CI remain unverified.
The thresholds are initial engineering choices, not trained confidence
scores. No additional dependencies or paid API are introduced.
