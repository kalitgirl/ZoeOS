# ZoeMemory RC25 — advisory response self-assessment

Ordinary model-backed conversation now receives fixed guidance to
distinguish assumptions, plans and owner-reported information from
verified results. A deterministic local assessment runs after the
existing creator-attribution correction, without a second model
request. Skill execution, local identity replies and avatar command
routing are unchanged.

The assessment flags narrow explicit first-person completed-action
sentences (for example, "I ran the tests.") on the ordinary model
path, which has no corresponding skill execution receipt. It also
flags explicit objective-status sentences that conflict with the
bounded RC24 objective packet supplied for that request. Unknown
objectives are not inferred. Matching owner-reported states do not
establish factual accuracy. An empty successful provider response
becomes an explicit failure instead of a fabricated success. Replies
over 24,000 characters are marked review-needed with assessment_limit
rather than scanned. The original reply is preserved with a fixed
review notice for the two possible-claim findings; no automatic
retry, research, tool call, goal mutation or permission change.
The response metadata carries the assessment status and fixed issue
codes, not a confidence score. no_findings is not a pass or proof
of truth. The assessment is advisory and does not independently
verify facts, detect arbitrary contradictions, establish knowledge
gaps, or determine whether clarification is necessary. Quoted or
fenced lines are skipped heuristically; false positives and missed
claims remain possible. The normal dialogue retention policy is
unchanged; a flagged response may still appear in historical context.

The existing benchmarks/cognitive_eval harness, trusted paid-run
approval rules and benchmark inputs remain unchanged. No additional
model call, external dependency, paid service or live evaluation.

## Executed validation

In /mnt/data/zoe_rc25, the selected RC24 staged subset plus ten
response-assessment tests ran locally: 199 Python and 45 Node tests
passed (244 total), zero failures/skips. The tests exercise the
assessment policy and warning construction with synthetic responses
and RC24 objective packets. Exact tested Git blobs:
- response_assessment.py: 9663e3077a4f87e70c0f62df9482fa84dbc6c7e9
- test_response_assessment.py: 5bb294bfbf9f006c9d1a188d391acb27b96f5d39

Commands:
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.js

The selected subset is not a full checkout; existing mocks and
synthetic audio remain. The changed CognitiveSession integration,
real model responses, native runtime, browser and full CI have not
been executed in this fixture. No measured reasoning-quality gain,
release approval, merge or deployment is claimed.
