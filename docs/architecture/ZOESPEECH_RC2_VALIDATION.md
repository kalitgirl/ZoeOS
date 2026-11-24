# ZoeSpeech v1.0 RC2 — conversation lifecycle

Separate gates for pending chat reply and active playback now prevent a
microphone restart until both have completed. Resume callbacks carry a
revision and a conversation generation, so stale timers, microtasks and
startup rejections cannot restart or disable a newer conversation.
The app reports speech completion separately from chat request completion,
handles unavailable speech synthesis and external voice cancellation,
ignores cancelled startup failures, and disables conversation on incomplete
live recognition. Explicit startup cancellation does not re-arm capture.

The previous explicit voice-send cue and pristine-draft requirements remain.
No automatic command execution or permission changes are introduced.
The existing review-before-send default is unchanged.

## Validation

Node v22.16.0: 10 controller tests passed, 0 failed, 0 skipped.
Locally executed files matched Git blob hashes:
- controller: 01a3114dcba4ef8210b76bd928d357df4fbed6e1
- tests: bb6db3c01a957b0e843a7694e69fe0cdbf337c1b

```sh
node --test tests/zoespeech_conversation.test.js
```

The test suite uses deterministic mock scheduling and capture callbacks;
it is not actual browser playback, microphone capture or full app
integration. The application wiring changes are not covered by this
isolated run. Outstanding work includes playback watchdogs and native
voice integration, real-audio tests, ONNX Runtime checks and repository CI.
PR remains draft; RC2 is an engineering milestone, not a stable release.
