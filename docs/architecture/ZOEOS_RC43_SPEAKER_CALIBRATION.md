# RC43 — offline speaker calibration

This offline evaluator consumes supplied target/exclusion cosine scores.
It does not extract embeddings, access microphones, load models, change
environment settings, or establish identity. Use authorised local
recordings only and keep score files private.

Input JSON has exactly schema_version (integer 1), encoder_sha256,
target_reference_sha256, exclusion_reference_sha256 and rows. Digests
are lowercase 64-character hex; reference digests must differ.
Each row contains case_id, group_id, split (calibration or heldout),
category (owner, zoe, other, echo, noise), target_score and
exclusion_score (finite numbers in [-1,1]). Case IDs must be unique;
groups cannot cross splits. Each category in each split requires at
least five distinct groups. Maximum 5000 rows and 2 MB. Group IDs
must represent actual source recording/session groups, including derived
versions of those recordings. The parser checks labels, not actual
independence, source content, consent, encoder identity or provenance.
No actual audio or embeddings are collected by this module.

The 110-setting grid uses target thresholds .50–1.00 and margins
.05–.50, both in .05 increments. Selection uses calibration only.
The exploratory policy allows at most 20% observed owner false rejects
and zero observed false accepts in each negative category. Choose the
lowest owner error count, breaking ties by higher threshold then higher
margin. Evaluate the selected pair once on supplied held-out scores.
An unmet held-out criterion does not trigger threshold retuning.
Report the default .80/.10 baseline on both splits, per-category
counts and error rates, the candidate if one exists, input hash and
context digests. No raw scores or case IDs in output. Run:

    python -m zoeos_integration.speaker_calibration scores.json

These engineering defaults are not safety or deployment criteria.
Five groups per cell are only a minimal exploratory sample; zero
observed errors does not establish zero population error. Rates are
per scored case, not group-balanced, and exclude clips without usable
scores. The caller must retain and report extraction failures separately
before claiming end-to-end accuracy. Use fresh held-out data after any
tuning based on this report. Real reference extraction and voice
isolation remain separate work. No automatic live settings update.

## Executed verification

Copied RC42 focused fixture to /mnt/data/zoe_rc43. Ran:
    python -m unittest discover -s tests -p 'test_*.py' -q
    node --test tests/*.test.js

60 Python and 35 JavaScript tests passed (95 total), including ten new
calibration tests. Separate subprocess CLI smoke tests accepted synthetic
score evidence and rejected invalid input. Exact tested Git blobs:
- speaker_calibration.py: 0d16ec24fbb38e7746630583591a1035acba186c
- test_speaker_calibration.py: 6ac615a749be23d1dbf07610416a95c5f3f2617f

The fixture is a selected subset with prior mocks and synthetic signals.
No actual speaker scores, real audio accuracy, full CI, native runtime,
new dependencies, paid calls, model downloads, merge or deployment.
