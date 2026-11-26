# ZoeSpeech v1.0 RC3 — ZoeVoiceGen playback reliability

The existing local-host ZoeVoiceGen TTS bridge has a single active playback
job. Requests can be aborted, old playback events are ignored, and fallback
is allowed once, only before a server reply actually starts. An error after
playback starts ends the reply rather than speaking it again. Silent audio
priming is isolated from reply audio. Server audio must use the expected
same-origin artifact endpoint. The conversation playback gate is reacquired
after replacing an earlier reply.

Watchdogs: health request 8 seconds, server preparation 45 seconds, playback
start 15 seconds, and a bounded 15–300 second playback budget based on text
length. These are engineering defaults, not measured device latency.
Cancelling the browser request does not guarantee that the server-side
synthesis job stops. The OS/browser TTS fallback is retained; its actual
voice availability and network behaviour depend on the platform. No paid
API or new external service is introduced.

## Validation

Node v22.16.0: seven tests passed, no failures or skips, on files verified
against these Git blob hashes:
- voice-output.js: 1db89a1be99c01ac1b1b485fee59ef006d5e3f4c
- zoespeech_voice_output.test.js: b4e9fe12a2bc8d48a7b9e31922c8f638f79a746a

```sh
node --test tests/zoespeech_voice_output.test.js
```

Tests use mocked Web Audio/HTML audio, browser speech synthesis, fetch and
timers. They cover exactly-once completion, duplicate fallback prevention,
abort, timeout, delayed callbacks, post-start failure and primer isolation.
No actual audio is played or generated in these tests. The app wiring,
Safari/WKWebView autoplay behaviour, real ZoeVoiceGen backend performance,
physical microphone and speaker handoff, ONNX Runtime verification, and
full CI remain outstanding. PR stays in draft; not a production release.
