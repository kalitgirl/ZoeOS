# ZoeEvolution RC32 — adaptive experimental strategy triage

RC32 reads the private RC31 comparison history to classify an explicitly
supplied list of one to sixteen distinct candidate revisions against
one exact suite digest and baseline revision. It preserves input order
within each group. Any retained failed comparison takes precedence over
incomplete or favourable comparisons; incomplete results take precedence
over favourable results. Candidates without retained observations are
labelled as such, not assumed untested in the real world.

Each group includes fixed next-check advice and each candidate includes
its matching protocol fingerprints and counts. Prior failure recommends
investigating the failure or considering an alternative reviewed candidate.
Favourable results require independent reproduction. Expired history
and other baseline/suite combinations cannot influence the report.

The report is advisory, not a quality ranking. Different protocols under
the same suite digest can have different case lists or thresholds, and
records are not independent attestations or independent statistical trials.
It does not select a winner, adjust the trusted proposal engine, transfer
learning between revisions, automatically retry, execute or promote anything.
No new persistent state or permissions. The existing verified-outcome
journal and promotion gates remain unchanged.

Local usage (stop other runtime writers sharing this memory directory):

    python -m zoeos_integration.adaptive_experiment_strategy --memory-dir /path/to/private/memory --candidates candidates.json

The JSON file contains exactly suite (64 lowercase hex), baseline
(40 lowercase hex), and candidates (list of 40 lowercase hex revisions).
The CLI rejects files over 8192 bytes, malformed or duplicate JSON keys,
duplicate candidates and the baseline as a candidate. Existing Memory
loading can prune expired records.

## Executed validation

Selected RC31 fixture copied to /mnt/data/zoe_rc32. Executed:
    python -m unittest discover -s tests -p 'test_*.py'
    node --test tests/*.test.js

274 Python and 45 JavaScript tests passed (319 total). Ten new tests
cover missing history, prior failure, later favourable results, incomplete
results, exact scope, invalid inputs, expiry, clear, restart and report
isolation. A separate subprocess CLI smoke test classified synthetic
failed and alternative candidates and rejected oversized input.

Exact tested and committed blobs:
- adaptive_experiment_strategy.py: 10c1dbff79ca1d7ebf2cf2ecdaaaab76c76469f7
- test_adaptive_experiment_strategy.py: 734adabc1a48bde32201620f9400af576474c7d8

This is a selected staged fixture with prior mocks and synthetic audio,
not full CI or evidence of improved real-world strategy quality. No
new paid API, model call, external dependency, merge or deployment.
