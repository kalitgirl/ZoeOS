# RC84 — confirmed local cognitive response binding

Adds trusted runtime method respond_confirmed_voice(generation,
owner_authorized=True). It consumes the RC83 confirmed user text,
enters THINKING and calls the existing cognitive session with
local_voice_only=True outside the runtime lock. The cognitive session
accepts that mode only for its exact built-in LocalFallbackTransport,
without attachments/history, and blocks recognised skill requests
before attachment resolution or execution. This avoids initiating
paid provider calls or executable skills through the new route.
No new transport, provider, model or dependency is introduced.

The response is bound to the same generation and accepted only if
successful, local, non-skill and bounded. An in-flight response
prevents transition to SPEAKING until a result is bound. Cancellation
or generation replacement discards stale results. Completion checks
both the confirmed user text and bound assistant text. Local fallback
messages are not eligible for memory retention; successful eligible
local identity/avatar replies continue through the existing memory
bridge. No memory is written by response generation itself.

Actual local command:
    python -m unittest discover -s tests -v
30/30 passed in 0.027s (24 earlier RC80–83 tests and six RC84 tests).
Selected-source fixture reused actual turn, confirmation, assembly
and lifecycle code; cognitive session, ASR, memory bridge, activity
bus and chat gate were mocked. Threading was real. Tested local blobs
match committed files:
- 57824a1e00d604f3264b389db5e1cca7d00c6376 (reply)
- 8786d1d8a4aa01fe4cbf088a72f59e4560b3dacf (lifecycle)
- 0471c3b3b99f64767ac1d18761ae4355bd6c3373 (tests)

The cognitive-session gate and runtime wrapper were inspected and
committed but not executed in a full cognitive session or application.
A custom or modified trusted session is outside this contract.
Legacy trusted claim/advance/complete remains compatible, not governed
by this optional reply path. No previous-conversation recall is passed
to the fallback; it cannot provide model-backed continuity. Personality,
retention and evolution policies are unchanged. No full cognitive
model, real speech recognition, speech playback, browser connection,
full suite or hosted CI pass verified. Cancellation invalidates
results, not necessarily executing work. No paid services initiated,
production activation or merge.

Next: validate the actual local cognitive-session gate and full
trusted host lifecycle; connect a supported free local model with
explicit capability checks before introducing owner-opted-in recall.
