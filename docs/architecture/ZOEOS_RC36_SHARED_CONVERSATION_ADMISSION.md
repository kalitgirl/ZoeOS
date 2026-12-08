# RC36 — shared conversation admission

The existing ChatGate now supports a separate voice-owned reservation,
using the same nonblocking admission lock as text chat and idle-memory
preparation. Host-managed voice begin reserves that slot before entering
LISTENING. Completion, cancellation, invalidation and terminal transitions
release only the voice reservation. Ordinary text requests are rejected
with chat_busy while the voice reservation is held; voice begin returns
false while a text request owns the slot. Existing local-control bypasses,
request-ID-based text cancellation and owner authorization are preserved.

Runtime's RC35 lock still serializes voice lifecycle transitions. An old
generation cannot complete or release a newer active voice turn. Voice
cancellation cannot release a text reservation, and the text request ID
does not cancel a voice reservation. Failed memory writes and a rejected
voice begin returning to IDLE release the reservation. Unexpected external
failures that leave a voice state active require host cancellation.
An abandoned active voice turn must be completed or explicitly cancelled
by its host; no new timeout is added.

Scope: this is host-managed lifecycle admission, not a change to microphone
capture or audio playback. The inspected server.py does not invoke the
separate begin/advance/complete voice lifecycle methods; normal dictated
chat already uses ordinary chat admission. No live full-duplex provider
cancellation, automatic barge-in, chronological voice/text history
reconciliation or independently verified audio delivery is added.
RC34 voice-context and RC35 memory-invalidation behavior is preserved.
No new permission, dependency or paid request.

## Fresh local tests

Copied the available RC35 focused fixture to /mnt/data/zoe_rc36.
Executed python -m unittest discover -s tests -v. All 20 tests passed:
ten RC35 lifecycle tests (fixture updated to include ChatGate) and ten
new unified-admission tests. The tests use real gate, lifecycle, activity
and memory-bridge modules, a lightweight runtime namespace, a mocked
memory writer and simulated text requests, including a concurrent thread.
The tested Git blob hashes match the committed versions:

- chat_lifecycle.py: 489bf4f149a3504d9c945fc69fea9d309c6e544c
- voice_turn_lifecycle.py: 335d4e1208d614b38f7267d12efa537bf131910b
- test_voice_turn_lifecycle.py: a07b8972882c180a82f522ed4d47185a2392a8da
- test_unified_conversation.py: 2511ff3379e790149c997dd34798fbb6491b92c5

The focused fixture is not a full repository checkout. Earlier aggregate
regression counts were not rerun. Real runtime/server/browser integration,
audio hardware testing and CI remain outstanding. No workflow run was
returned for the inspected head 39795b71b8eb08979ac12aae0433d9449e3ee499.
The PR was initially mergeable but reported nonmergeable at that inspection;
concurrent branch changes are not overwritten. No merge or release approval.
