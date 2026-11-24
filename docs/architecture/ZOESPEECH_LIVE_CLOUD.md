# ZoeSpeech Live Cloud transport

This stacked development branch adds a real host-side OpenAI Realtime WebSocket
adapter, not repeated file uploads. Browser/ChatBox wiring is a follow-up.
The existing local live UI and file transcription stay in PR #422.

The transport is explicitly opt-in:
```sh
python -m pip install websocket-client==1.8.0
export ZOEOS_TRANSCRIPTION_PROVIDER=cloud_live
export ZOEOS_CLOUD_TRANSCRIPTION=1
```
The host must already have its private OPENAI_API_KEY. Do not enable this mode
in the normal UI until its client adapter is connected. API charges may apply.

All five endpoints require the existing owner-session authentication, with
a randomly generated X-ZoeSpeech-Session header after start:
- POST /api/voice/live/cloud/start (empty body)
- POST /api/voice/live/cloud/append (application/octet-stream, mono PCM16 LE,
  24000 Hz, <=48000 bytes, X-ZoeSpeech-Sequence starting at 0)
- POST /api/voice/live/cloud/status (empty body; returns provisional text)
- POST /api/voice/live/cloud/commit (empty body; one manual audio turn)
- POST /api/voice/live/cloud/cancel (empty body; closes socket)

No automatic command execution. UI must show provisional text separately and
only apply confirmed transcript when final=true, preserving user's draft.
Session is bounded to 60 seconds of audio, 150 seconds of wall time, one active
owner session, one committed turn, and sequential chunks. Model has no server
VAD in this configuration; future client-side VAD and continuous-turn management
are separate work. No API key or provider raw error is returned to browser.
No automatic fallback from local to cloud. No audio stored by adapter.

Reference: https://developers.openai.com/api/docs/guides/realtime-transcription
Run offline protocol tests:
```sh
python -m unittest discover -s tests -p test_zoespeech_realtime.py
```
Live provider handshake, HTTP integration, hardware latency and microphone
client integration remain unverified.
