# RC65 — supervised research ASR host

Adds ResearchHost.attach(runtime, supervisor, owner_authorized=True)
for trusted host code. Attachment transfers ownership of the supplied
supervisor only on success, while the conversation is idle and no
research host/handoff is attached. No model is loaded on attachment.
The existing RC64 lifecycle binds listening generations automatically.
measure(generation, path, timeout=45, owner_authorized=True) validates
the listening generation, releases the runtime lock during inference,
then claims the exact completed ticket under the runtime lock.
Only research metrics from the trusted supervisor are returned; no
conversation state, text submission, playback or memory is modified.

detach(owner_authorized=True) disables the hook under the runtime
lock, closes admission and the supervisor outside that lock, and
releases the ownership slot after successful cleanup. A failed close
retains the ownership slot for explicit retry. New attachment is
blocked during cleanup. The existing live turn remains unchanged.

Local focused suite: 21/21 passed in 3.791 seconds (16 RC63/64
regressions, five new RC65 tests). Real spawned Python child processes,
a simulated decoder and minimal runtime fixture were used. Tests
verified PID reuse, process cancellation and replacement, cancellation
on leaving listening, detachment and attachment/authorization guards.
Exact new tested Git blobs:
- 0af2c1eec00f1a8f2d2ce309f89c569bd89a70e4 research_asr_host.py
- d5805badae6df929d830be1196bd7e413ca79716 test_research_asr_host.py
The copied admission, process, handoff, lifecycle, activity and turn
state source hashes also matched the inspected branch.

This is a trusted host API, not an exposed endpoint. Full application
wiring, concurrent detach failure/retry stress, production shutdown
integration, real model execution and hosted CI remain unverified.
No hard real-time shutdown guarantee or descendant-process cleanup
claim. No new dependencies, model downloads, paid services, live
activation or merge. Next: integrate explicit host shutdown ownership
with the application and verify failure/retry and resource cleanup.
