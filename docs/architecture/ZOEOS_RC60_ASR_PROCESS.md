# RC60 — supervised reusable ASR process

Adds a research-only multiprocessing supervisor around the RC59 session.
The default spawn context isolates model execution from the caller.
The worker loads once, acknowledges readiness, then processes one
audio path at a time. A monotonic request ID binds every reply to
its admitted request. No backlog: overlapping calls fail as busy.
The caller may supply a threading Event for cancellation; the default
request deadline is 45 seconds (allowed range >0 to 300 seconds),
including cold startup. Cancellation or timeout discards the process
and pipe; a subsequent call starts a fresh worker. Failed inference
is not automatically replayed. Closing stops the worker.

Use from a guarded Python entry point on a provisioned trusted host:
    with Supervisor(args=('native', (checkpoint, digest, version))) as s:
        result = s.transcribe(audio_path, timeout=45)
For ONNX use args=('onnx', (directory, manifest, digest)).
Returns the RC59 research metrics, not transcript text. No live
conversation admission or microphone connection.

Executed five local tests with real spawned Python processes and
simulated sessions: reuse/close, timeout/restart, cancel/busy/restart,
decoder failure/restart, and pre-cancellation/invalid timeout.
5/5 passed in 4.290 seconds. Verified committed source/test hashes:
- 1ac69243fe8ad0ec974dbcc78079bdab922ff7ca
- aca2961fbee48f5f1dfc246cc24ced9716abde5e

Limitations: no hard real-time guarantee; process creation, pipe
send/receive and cleanup can exceed the request deadline. close waits
for the admitted call; cancel it separately if needed. Cleanup
targets the direct child, not an arbitrary descendant process tree.
The pipe assumes a trusted worker, not untrusted IPC. Session limit
remains 64 successful calls per child; the next failed call triggers
recycling, not automatic replay. Actual Whisper/ONNX loading,
cross-platform behavior, model latency, real audio, live routing and
hosted CI are unverified. No dependencies, model weights, paid compute,
production activation or merge.

Next: add a bounded, generation-aware utterance admission interface
and validate cancellation/late-result rejection at the conversation
boundary without activating research ASR.
