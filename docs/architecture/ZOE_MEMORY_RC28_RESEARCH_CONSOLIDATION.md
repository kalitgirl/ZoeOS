# ZoeMemory RC28 — retained research evidence

Private Memory now has a separate, owner-curated research observation
collection. It uses the existing atomic local memory writer, schema
validation, expiry pruning and rollback on write failure. Research is
not inserted into ordinary fact recall or automatically supplied to
the cognitive model.

With conversation memory enabled and an authorised owner session:

    /memory research add CLAIM_ID UTC_SECONDS supports|contradicts|unclear URL EXCERPT
    /memory research list
    /memory research review CLAIM_ID
    /memory research show CLAIM_ID
    /memory research forget CLAIM_ID CONFIRM

The supplied observation timestamp is an integer UTC Unix timestamp.
Each observation expires 180 days after that timestamp, not after
the storage or reading date. Future and expired observations are
rejected. The collection holds up to 64 observations; exact duplicates
do not renew retention. URLs containing query strings, fragments or
embedded credentials are rejected on ingestion. The existing secret
filter also applies to URLs and excerpts, but is not a complete
sensitive-data detector. Do not supply private links or secrets.
Stored excerpts are owner-supplied text, and the chat normaliser may
normalise whitespace before the command reaches Memory.

Review reports use the RC27 source-review implementation, preserving
source URL, observation time, supplied stance and SHA-256 of the
stored excerpt. A newer observation at the same URL is marked without
discarding conflicting older observations. This is not a verified
supersession decision. The review command displays up to 12 provenance
rows; show displays up to four recent excerpts with display bounds.
The local research_report method returns the complete bounded
provenance report. Reading never reinforces or promotes evidence.
Explicit research forget and full memory clear remove the relevant
stored records; ordinary fact recall remains separate.

No independent source retrieval, factual verification, permanent
promotion, autonomous experiment execution or new permissions.
The existing research-to-experiment planner is preserved and is not
automatically fed from this collection. Local source observations
are not measured benchmark outcomes or a basis for claiming model
improvement.

## Executed validation

Copied the RC27 staged subset to /mnt/data/zoe_rc28 and added the
new memory module and tests. All 11 focused tests passed, covering
restart persistence, duplicate retention, conflicting annotations,
expiry, invalid input, forgetting, rollback, capacity, bounded
excerpt display and malformed stored data. The combined selected
suite passed 230 Python and 45 JavaScript tests (275 total).

Exact tested Git blobs:
- research_memory.py: 6b57d2c74cca381f80c16a5854aeac8d97c96431
- conversation_memory.py: b54bfcb96a35b8661c1fc9a7261398f9108c1fcb
- test_research_memory.py: 19baa0f58422b4197490774395c1d8f510c6fca4

Commands:
    python -m unittest discover -s tests -p 'test_*.py'
    node --test tests/*.test.js

This is a staged subset with earlier mocks and synthetic audio,
not a full checkout. Runtime command dispatch, live research,
full CI and production deployment remain unverified.
No paid API or new dependency, merge or deployment.
