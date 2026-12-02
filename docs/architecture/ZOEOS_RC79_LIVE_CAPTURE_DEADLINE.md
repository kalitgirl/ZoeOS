# RC79 — terminal browser speech timeout and capture cleanup

The local live capture previously aborted its fetch at 90 seconds but
did not mark the capture terminal until fetch/JSON rejected. A late
response could therefore be accepted if abort was ignored or delayed.
RC79 makes the existing deadline terminal: discard queued audio, abort
the current request, stop capture and emit one incomplete end event.
Check ended after both fetch and JSON awaits. Normal drain still
completes only after all queued recognition windows are processed.
Resource release clears owned references before cleanup, attempts each
independent resource even after a disconnect error, and ignores
track-ended notifications after capture completion. A late microphone
grant after cancellation is released by the existing startup path.

Executed Node v22.16.0:
    node --test tests/zoespeech_live_deadline.test.js
6/6 passed, 191.977026 ms overall. Actual source executed in Node vm
with simulated browser APIs, deferred fetch/body promises, deterministic
timers and real AbortController. Tests cover late fetch and body
responses, normal drain, disconnect failures, late microphone grants,
and explicit cancellation. Exact original source blob verified:
655798632da599c9513bc71422ea60e08329dc2e.
Tested and committed source/test blobs match:
- ed3df447ad52fadb132f472482af7472cd87f9d1
- 4bcc2c2555cd81b48fb6d585a65e4872eb0ef21d

This protects the browser session, not server inference cancellation.
No guarantee that abort stops an already-running native model, that
browser timers run precisely in background tabs, or that failed native
resource cleanup physically releases hardware. Real microphone/browser
execution, complete application, full regression suite and hosted CI
were not tested. No real model inference, paid services, deployment,
default provider changes or merge. Next: server-side cancellation and
turn-generation linkage, preserving manual draft mode and research
isolation.
