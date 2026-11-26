# ZoeMemory RC27 — research source review

The RC26 evidence-gap report now includes fixed recommended verification
checks for current-source gaps, older observations, unavailable recall,
unmatched memory, owner-reported objectives and unresolved prerequisites.
This metadata is advisory and does not invoke research or change permissions.

The existing research_evidence.py experiment-planning CLI remains unchanged.
A separate offline source-review module accepts an explicitly supplied JSON
array of up to 64 source records (CLI input at most 256000 bytes).
Each record contains claim_id, url, observed_at (UTC Unix seconds), excerpt
(up to 2000 characters), and stance (supports, contradicts, unclear).
Example usage:

    python -m zoeos_integration.research_source_review --max-age-days 30 < supplied_sources.json > review.json

The output groups records by claim ID, records canonical URL, hostname,
observation date, supplied stance, and SHA-256 of the exact supplied
UTF-8 excerpt. It removes identical records, not conflicting annotations.
It flags conflicts, observations beyond a configurable age policy, and
single/multiple hostname evidence. No raw excerpt is duplicated in the
report; retain the original input separately if reproducibility is needed.
Avoid supplying secrets or private URLs (query strings are preserved).
The fingerprint is not a hash of a retrieved webpage or proof of provenance.
URL checks are syntactic only and do not authorize fetching.
Distinct hostnames are not independent publishers. Stances and timestamps
are supplied annotations, not facts inferred from source content.
Neither agreement nor recency establishes factual accuracy.
The report explicitly denies retrieval, independence verification,
factual verification and execution authority. No automatic retention
in ZoeMemory, browsing, verification or experiment execution is added.
The inspected web-research manifest is registered with a null entrypoint;
a connected, authorized live executor was not validated.

## Local validation

Executed in /mnt/data/zoe_rc27, selected prior fixture plus RC27:
219 Python tests and 45 JavaScript tests passed (264 total), no failures
or skips. Ten new tests cover deduplication, conflicts, supplied excerpt
fingerprints, age boundaries, validation and RC26 recommendations.
Exact tested Git blobs:
- research_source_review.py: 7991b786d1dc0a9e9e4a53978974262d1b282e56
- evidence_gaps.py: 11a4395541d732914d10df9aa64e4dde5e4f1fe1
- test_research_source_review.py: c29365fd8d62aacf1be7120a4028ca7285826076

Commands: python -m unittest discover -s tests -p 'test_*.py'
and node --test tests/*.test.js. The staged subset is not a complete
checkout and retains earlier mocks and synthetic audio. It does not
validate the existing research planner, live provider, CLI end-to-end
or full runtime. No new paid API, dependency, deployment or merge.
