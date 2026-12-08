# ZoeSpeech RC7 / ZoeMemory — reflective intelligence

The read-only reflection layer uses the existing integrity-checked
ExecutionLearningLedger and RC6 experience aggregation. It offers up to
12 deterministic diagnostic proposals ranked by recurring issue count.
Each includes a hypothesis, a concrete next check, a regression-test
requirement and an explicit approval boundary. No autonomous repository
changes, retries, grants or promotions are performed.

Owner-session-only GET routes:

- /api/cognitive/reflection
- /api/cognitive/reflection/compare?skill=animation&change_at=<URL-encoded ISO-8601 timestamp with timezone>

The comparison timestamp is owner-supplied and unverified. The default
comparison uses equal 14-day windows immediately before and after that
timestamp; the later window must be complete. At least 10 distinct closed
attempts per side are required. Success fractions count succeeded receipts
over succeeded, failed and blocked attempts; pending outcomes are shown
separately. Receipts crossing the window boundaries are excluded, and
duplicate/conflicting records are handled by RC6. More than 20,000 records
results in incomplete evidence rather than a truncated comparison.
Non-overlap of the two Wilson 95% intervals is a conservative descriptive
decision rule, not a formal causal test; overlapping intervals are
inconclusive. Workload mix, exclusions, confounding and dependence can
invalidate interpretation. No promotion is authorized by these results.
Owner review, existing Evolution proposal validation, regression tests
and actual artifact validation remain necessary.

Nine isolated unittest cases passed locally, with exact Git blobs:
- reflective_learning.py: 457a6e947a9c88592b7198b12a814f1975e7d71f
- test_reflective_learning.py: 0cdaf0b29c06d3a8833ccfb16f98d2b5da8a9c3a
- experience_memory.py: 8a175dd464c79e4462abdb4e2af8c88496f4caf4

Run: python -m unittest discover -s tests -p test_reflective_learning.py -v

Tests use simulated receipts and do not demonstrate a real improvement
in ZoeOS. The new routes have not been exercised end-to-end; automatic
binding to an approved intervention fingerprint, proposal persistence,
full CI and real-world evaluation remain outstanding. No new paid API
or dependency. Existing Evolution authority is unchanged.
