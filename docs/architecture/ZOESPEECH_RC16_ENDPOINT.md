# ZoeSpeech RC16 — adaptive conversation endpoint timing

The local conversation-mode and cloud live recognisers now share a
sample-clock energy detector. The browser loads zoespeech-endpoint.js
before the two engines; the cloud module retains its CommonJS
EndpointDetector export. Fixed mode remains available for compatibility.

Instead of treating each incoming audio packet as one energy frame, the
detector carries partial 10 ms frames across packet boundaries. It
requires 200 ms of accumulated active signal before recognising a turn;
initial inactivity of 250 ms resets unqualified activity. The base
endpoint silence is 1.2 seconds. In adaptive mode, a pause of at least
450 ms followed by at least 100 ms of continuous active signal adds
400 ms to that turn's endpoint allowance, up to 2.4 seconds. State is
reset for each capture. Once reached, the endpoint latches. Manual stop,
capture limits, transcription completeness, and the explicit optional
"Zoe send" confirmation remain unchanged. Cloud live already used
automatic endpoint detection; local automatic endpoint remains
conversation-mode only.

Cloud finish also no longer shadows the cancel function with a Boolean
argument when removing the abort listener. No change to the provider,
transcription model, memory policy, paid services or permissions.

## Local tests executed

Nine new Node tests passed against the exact Git blob files:
- zoeos_ui/web/zoespeech-endpoint.js: 91a7a36424ffb28d4939602079304c10b892f368
- tests/zoespeech_endpoint.test.js: 49a1b83c6253a55c4515128f7f3c694e0319f640

The RC15 staged source subset plus these files passed 125 Python and
26 Node tests (151 total) in the final local run, zero failures/skips.
Node v22.16.0. Commands:
- python -m unittest discover -s tests -p 'test_*.py'
- node --test tests/zoespeech_conversation.test.js tests/zoespeech_voice_output.test.js tests/zoespeech_endpoint.test.js

The new tests use synthetic amplitude blocks, multiple sample rates,
and packet sizes; they do not measure speech recognition accuracy or
actual conversational latency. The energy threshold is not a trained VAD.
Loud background noise may still delay an endpoint; a first pause longer
than 1.2 seconds can end a turn before adaptation has occurred. Local
recognition window splitting remains unchanged; it is separate from
turn ending. The bounded timing values are engineering defaults, not
personalised learned settings. Browser wiring, actual devices, the
cloud cleanup change, and full repository CI remain unverified.
Previously documented mocks and isolated strategy fixture remain in
the staged tests. No merge or deployment.
