# ZoeSpeech v1.0 RC1 — wake session lifecycle hardening

Release-candidate engineering milestone, not a production release.

Previously, append held the global wake-session lock across model inference,
including the potentially slow local Whisper confirmation. Cancellation
and expiry could therefore wait for inference. The new separate inference
lock bounds concurrent recognition to one operation while allowing session
cancellation and expiry to invalidate the session. After inference returns,
session identity, expiry and backend readiness are rechecked before publishing
a wake event. An old result cannot activate a new or expired session.
In-flight native inference is not forcibly terminated: the model remains
referenced until it returns, and a fresh session is refused while it runs.

Unknown backend configuration now fails closed instead of silently using
Whisper. The browser rejects malformed wake responses and closes resources
on failed startup. This does not eliminate queue overrun on slow CPU models.

Three isolated Python regression tests ran successfully against the exact
committed keyword module (blob c23a7b9ef32844ce242e02644e3ceec00eab4358)
and release test module (blob 1adf0c60a32143012ff6a10c4732f5a2d09456de).
The test models are mocked; the checks exercise concurrent cancellation,
expiry before publishing a wake and invalid configuration. No hardware
or real speech is tested.

```sh
python -m unittest discover -s tests -p test_zoespeech_wake_release.py -v
```

PR #422 remains a draft. Earlier workflow failures are unresolved; the
initial head inspected for this milestone returned no associated runs.
Do not claim CI success or production readiness. Actual human-audio
evaluation, end-to-end local confirmation, official ONNX Runtime validation,
native-device microphone testing and full repository CI are still required.
