# ZoeEvolution RC33 — testable experimental hypotheses

The new offline experiment_hypotheses module reads retained RC31 comparison
summaries within one exact suite digest and baseline revision. It complements
RC32 strategy triage without changing the trusted proposal engine, verified
outcome journal or existing execution and promotion gates.

Two or more retained records of the same issue category produce a fixed,
testable hypothesis, suggested diagnostic check and acceptance criterion.
The three categories are regression_detected, threshold_not_met and
incomplete_results. Each proposal includes distinct candidate revisions,
protocol fingerprints, record counts and a distinction between repeated
issues for one candidate and issues across multiple candidates. Ordering
is by candidate coverage then record count, not estimated likelihood or
causal certainty. Later favourable comparisons do not erase earlier
failures. Expired and cleared records are excluded.

Different protocols may use different cases or thresholds even under one
suite digest; records are not independent replications. Recover the
original protocol and case results before evaluating the hypotheses.
No diagnosis of a specific root cause or generation of new candidate
code is performed. Acceptance criteria describe review requirements, not
a new executable validation gate. No automatic retry, execution,
promotion or learning signal is issued.

Local use, with other writers to the private memory directory stopped:

    python -m zoeos_integration.experiment_hypotheses --memory-dir /path/to/private/memory --suite SUITE_SHA256 --baseline BASELINE_REVISION

Existing Memory loading may prune expired records. The command emits a
JSON advisory report and does not write proposals into persistent memory.

## Executed validation

Copied the RC32 selected staged fixture to /mnt/data/zoe_rc33.
Ten new Python tests passed. The full selected fixture passed
284 Python and 45 JavaScript tests (329 total), zero failures.
Tests cover recurrence, same/multiple candidates, acceptance criteria,
historical failures, exact scope, expiry, clearing, read-only reports,
input validation and proposal ordering.

Exact tested and committed Git blobs:
- experiment_hypotheses.py: 3418d6ae665c4041525c85699963fa2064f8f554
- test_experiment_hypotheses.py: 4e5f41aecc0c17f13f15474042d5c126ad1bb92f

Commands:
    python -m unittest discover -s tests -p 'test_*.py'
    node --test tests/*.test.js

This is a selected fixture with earlier mocks and synthetic audio, not
the full repository. The new tests use synthetic comparison outcomes
and actual local memory persistence. The CLI itself, native runtime,
full CI and measured real-world improvement remain unverified.
No additional paid API, external dependency, merge or deployment.
