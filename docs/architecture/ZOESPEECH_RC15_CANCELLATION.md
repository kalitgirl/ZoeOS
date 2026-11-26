# ZoeSpeech RC15 — targeted reply interruption

The existing single-flight ChatGate supports optional owner-authorized
32-character lowercase hexadecimal request IDs. Cancellation accepts only
the matching active ID while the gate remains open. The atomic seal()
closes the cancellation window before normal reply commitment.
A cancelled request retains its admission lock until the handler exits,
preventing overlapping execution. Old IDs must not be reused.

POST /api/chat/cancel accepts exactly {"request_id":"..."} and requires
the owner session. 202 means a cancellation request was accepted, not
that a running provider or skill has stopped. 409 means no matching
cancellable request. Ordinary chat may still run without an ID, but it
cannot be cancelled through this route. No model or tool is called by
the cancellation endpoint.

Normal runtime replies check cancellation before model dispatch and again
at completion; cancellation removes only the pending user turn, preserves
prior dialogue, and emits a neutral discarded_reply notice. Provider
exceptions after cancellation also produce the neutral notice. A request
can still start in the race between the pre-dispatch check and invocation.
There is no forcible interruption of an HTTP provider, native inference,
or external tool; earlier side effects and execution receipts remain.
The cancellation mechanism is process-local and does not deduplicate
sequential requests or reused identifiers.

The browser generates a fresh random ID per ordinary request. The existing
microphone button requests reply cancellation while waiting for chat,
and interrupts speech when speaking. Local management commands are
excluded. New typed chat stops previous speech; pagehide also stops it.
The browser keeps its pending gate until the original request settles,
and does not speak a discarded reply or automatically restore its draft.
Cancellation before server admission may not be accepted. An already
committed or delivered response cannot be recalled. Fast local recall
and other early-return paths do not implement the normal reply seal;
their request may finish before the cancellation request is processed.
There is no guarantee that in-flight avatar events or already displayed
content can be reversed.

## Verified local results

Executed the selected RC14 source subset plus seven targeted cancellation
tests: 125 Python tests and 17 Node tests passed, zero failures/skips
(142 total). The tested module and new test match Git blobs:
- chat_lifecycle.py: 7778020763588c312b125f2583d05e14cb1ea419
- test_chat_cancellation.py: 5bfced4ebb42c50e922f233e05d4285136390b1e

Run: python -m unittest discover -s tests -p test_chat_cancellation.py -v

The tests exercise the actual gate with threads, not the server, real
provider or microphone. A new runtime integration test is committed
but not executed; the earlier four runtime integration cases also remain
unexecuted. Browser behavior changes have not been tested end-to-end.
The latest inspected head 3a29fc2ee819f829de40fb03272980b7492056ac
returned no workflow runs; previous inspected RC14 workflows failed.
No successful full CI, native macOS validation, deployment or merge.
No new dependencies or paid APIs.
