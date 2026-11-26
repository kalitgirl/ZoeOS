# ZoeOS RC34 — integration repair and CI triage

At inspection, draft PR #422 head 4a42323cf489de0c57baf523ea1d0fffd25c340f
was mergeable and the compare endpoint reported 388 ahead, 0 behind.
No workflow runs were returned for that head. A prior inspected head
57082d9305fb6f7cd262e9cbcab951af09b54278 returned 12 failed PR workflows.
Runtime, source snapshot and macOS jobs returned empty step lists and
HTTP 404 BlobNotFound when requesting logs. Root causes cannot be
established from these results. No workflow has been disabled or
weakened; no paid workflows rerun. Mergeability can change as other
writers update the branch or main.

Code review found a separate concrete defect in voice_turn_context:
RuntimeMessage stores content, not text. The method also did not
enforce the existing memory_model_context opt-in. The corrected helper
uses content, maps roles, bounds the history to 12 recent messages,
excludes malformed/future/expired timestamps, fails closed on attachment
context, enforces exact owner authorisation and model-memory opt-in,
and uses the existing recall adapter and working-memory selection.
The runtime delegates to this helper. The existing runtime integration
test was updated to use real Memory, ISO timestamps and the actual
facts/turns recall envelope.

Fresh local execution in /mnt/data/zoe_rc33: 284 Python + 45 JS passed.
Fresh local execution in /mnt/data/zoe_rc34: 293 Python + 45 JS passed
(338 total), including nine new helper tests using real Memory and a
lightweight runtime fixture with a mocked recall adapter. Exact tested
Git blobs: voice_memory_context.py 8b8ae396c718e83aba7191288f66713ed48613c9,
test_voice_memory_context.py ae278cf877719db9c66ae171ca48c7bfe8da939e.
The full runtime integration test was updated but not executed locally.
The staged fixture is not a full repository checkout and contains
earlier mocks and synthetic audio. No evidence links this defect to
the CI failures; full integration and merge compatibility remain
unverified. No deployment or merge, additional paid API or dependency.
