# ZoeSpeech RC14 — cognitive request lifecycle

The shared runtime admits only one ordinary chat call at a time. A second
ordinary request returns chat_busy without invoking the model or executor.
The gate is released in finally, including on exceptions. The explicit
local /memory, /style, /goal and /personality namespaces remain responsive
during a pending request; existing owner authorization and local command
validation still apply. This relies on those namespaces remaining purely
local and never dispatching skills.

If a successful forget or clear increments the memory revision before
the ongoing turn reaches its completion lock, the stale reply is discarded
before avatar or conversation history updates. The returned response
contains only a neutral notice; it does not expose the old reply, attachments
or execution receipt. The browser does not speak or render that old result,
and does not restore the old draft for accidental resubmission. The owner
is warned that a previously started external action may still have run.
This is reply invalidation, not cancellation of network requests or tools.
The existing execution ledger remains intact.

Direct recall of the last saved reply is now always text-only (not TTS),
irrespective of the memory model-context setting. No change to model
provider consent or underlying memory retention policy.

## Local verification

Five new single-flight tests passed using real Python threads and a simulated
chat handler. Git blobs matched the tested local module and test:
- chat_lifecycle.py: af3153143ed7cf7f00f9fc7040a11769f00164d1
- test_chat_lifecycle.py: b418bca2bb163460331863410e393093dd4675ec

The combined staged RC13 subset plus new tests passed: 118 Python tests
and 17 JavaScript tests (135 total, zero failures). Earlier mocks, synthetic
audio and the isolated strategy validation fixture remain in that subset.

Four additional runtime-level tests were committed in
tests/test_runtime_chat_lifecycle.py for clear during a response, busy
admission, unauthorized clear, and text-only local recall. They have not
been executed in the staged subset. Run these in a full repository checkout.
The actual browser handling, HTTP concurrency and runtime wiring are not
verified end-to-end by the five executed tests. No claim of full CI success.

## Remaining boundaries

The gate is process-local; it does not coordinate multiple processes.
Clear cannot revoke a response already returned before the revision changed,
remove content already shown in another browser, or retract data previously
sent to a provider. A blocked ordinary call waits for the ongoing request
to finish; no automatic retries are performed by the new gate.
The existing same-tab pending-chat UI does not yet allow issuing a concurrent
clear; another authorized client can use the local control while a call runs.
The source snapshot is a draft; no merge, deployment, external dependency,
or paid API introduced.
