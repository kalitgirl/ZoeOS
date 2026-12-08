# ZoeEvolution RC30 — controlled experimental comparisons

This offline evaluator complements the RC29 proposal bridge. It accepts
three bounded JSON files: a protocol, baseline case results and candidate
case results. The operator supplies the expected SHA-256 of the exact
protocol bytes, recorded before testing. The evaluator checks matching
protocol and suite digests, distinct pinned source revisions and identical
case IDs (10–1000 unique cases). It does not prove that those source
revisions or the suite were actually executed or that the protocol was
registered before testing.

Protocol fields: schema_version (1), experiment_id, suite_sha256,
baseline_revision, candidate_revision, cases (list of IDs),
min_gain_bps and min_candidate_bps (integer basis points, 1–10000).
Each results file contains schema_version (1), protocol_sha256,
suite_sha256, revision, cases (object mapping each pinned case ID
to pass, fail, error or skip). Each file is limited to 1 MB.
Duplicate JSON keys and missing/extra cases are rejected.

Run from a trusted local shell:
    python -m zoeos_integration.controlled_experiment --protocol protocol.json --baseline baseline.json --candidate candidate.json --protocol-sha256 EXPECTED_DIGEST

Any error or skip marks the comparison incomplete. Any baseline pass
lost in the candidate vetoes a positive comparison, even if the total
score improves. Otherwise both the minimum absolute candidate pass
rate and the minimum improvement must be met. Thresholds are compared
using integer arithmetic. A positive comparison is labelled
criteria_met_for_review, never approved, verified or promoted. Reports
include exact input fingerprints and improved/regressed/incomplete case
IDs. They are descriptive paired comparisons, not statistical proof of
generalisation. No code execution, source retrieval, model calls,
automatic integration into promotion gates or changes to existing
permissions. Actual experiment execution and independent measurement
remain separate tasks.

## Executed validation

Selected local RC29 fixture copied to /mnt/data/zoe_rc30. Added the
evaluator and 12 focused tests. All 254 Python and 45 JavaScript tests
passed (299 total). The new tests cover exact acceptance boundaries,
regression veto, skipped/errored cases, pinned protocol mismatch,
revision and suite mismatches, case-set integrity, malformed and
oversized input, result fingerprints and no-gain rejection.

Exact tested and committed Git blobs:
- controlled_experiment.py: d770c6d7558d5218f4d7ccc7e05f9bea8a306227
- test_controlled_experiment.py: 064c67811c1188c2234fd18e55dce2e836d98d71

Commands:
    python -m unittest discover -s tests -p 'test_*.py'
    node --test tests/*.test.js

The fixture is a selected subset, not a complete checkout, and retains
previous mocks and synthetic audio. The new tests use synthetic case
results; no real candidate improvement has been demonstrated. Full
CI and CLI end-to-end integration remain unverified. No new paid
API, external dependency, merge or deployment.
