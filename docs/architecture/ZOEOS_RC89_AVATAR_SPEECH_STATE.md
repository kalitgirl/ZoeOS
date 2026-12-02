# RC89 — playback-driven avatar speech state

The existing app.js speaking class and avatar semantic events remain
the only animation control path changed here. A playback start is
accepted once for the current speech revision. A finish is generated
once only for a started utterance, including replacement, explicit
interruption, cancellation and error. The local speaking class and
acoustic monitor are cleared synchronously, independent of server
event requests. Speech notifications are serialized in this browser
instance and stale responses cannot update its avatar status. The
start event no longer sends a copy of the spoken response as detail.

Actual local Node v22.16.0 execution:
    node --test tests/zoespeech_avatar_events.test.js tests/zoespeech_voice_output.test.js
17/17 passed (five new event tests, twelve existing playback tests),
132.670466 ms overall, using selected app.js sections and simulated
browser APIs. The tested app.js sections match the committed patch
by length and FNV-1a checksum (4314 UTF-16 code units, d14c140d).
The new test file's Git blob matches 0ffbd6ea01624a34f2afdb0516198901620a6729.
The existing runtime workflow now includes the new test.

This is browser-local semantic ordering, not a distributed event
protocol. An indefinitely pending HTTP request can stall subsequent
notifications; local animation cleanup is independent of that queue.
Multiple browser instances, other server avatar events, network
failure and page termination can still cause server-state divergence.
The full app, real browser playback, trained models and hosted CI are
not verified. Existing Live2D draft mouth and eye controls remain
reserved/inactive; no new phoneme/viseme animation, rig assets or
eyelash changes are claimed. No paid services, provider changes,
production activation or merge. Next: bounded authoritative
speech-event delivery and validated actual rig mouth controls.
