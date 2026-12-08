# ZoeMemory RC26 — evidence availability and freshness

The ordinary model-backed conversation path now inspects bounded evidence
before its existing generation request. Fixed advisory guidance explains
what is missing. No additional inference, retrieval, network request,
skill execution, automatic retry, or permission change is performed.

Recognised current-information phrases (such as "latest", "as of today",
and "current status") receive a current-source-missing warning in host
instructions. This path does not itself perform live verification.
Recognised explicit recall questions distinguish missing retained-memory
context from a supplied search with no usable observations. This does
not prove a conversation never occurred, and the model may still use
actual dialogue available in its existing history.

Up to six recalled facts and four turns are inspected, matching existing
model context bounds. Malformed, negative, future, or nonfinite observation
timestamps are ignored. When all usable supplied observations are at least
30 days old and the request asks for current information, an age warning
is added. Thirty days is a conservative engineering heuristic, not a
domain-specific freshness guarantee. Recent observations are not proof
of current truth. Objective context is revalidated; owner-reported state
and unresolved prerequisites are labelled accordingly.

Successful ordinary model replies (including empty-reply assessment
failures) include fixed issue codes, a bounded observation count and false
verification/authorization flags in evidence_gaps metadata. Raw memory
text is not copied into that report. Existing memory-model-context consent,
attachment exclusions for objectives, and skill routing remain unchanged.
No new persistent state. No guarantee that a model follows advisory
guidance; the existing RC25 response assessment remains a separate check.
These lexical rules can miss requests or flag incidental mentions. No
general knowledge-gap detection, external fact checking, or autonomous
research is claimed.

## Executed local validation

Copied the prior staged RC25 source subset to /mnt/data/zoe_rc26.
Ten focused Python tests passed. The complete selected fixture passed
209 Python and 45 Node tests (254 total), zero failures or skips.

Exact new Git blobs matched locally tested files:
- zoeos_integration/evidence_gaps.py: 4ab2f3fef0f6659412be71fe0ee93d631faf9c97
- tests/test_evidence_gaps.py: b60d575c6e4fcdae401d3c91c8255b40f392a892

Commands:
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.js

The selected fixture retains earlier mocks and synthetic audio and is
not a full checkout. The modified CognitiveSession integration and
live model behaviour were not exercised by the fixture. Full CI,
release readiness and measurable reasoning improvements remain unverified.
No paid API, additional dependency, deployment or merge.
