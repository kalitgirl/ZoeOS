# ZoeOS cloud speech recognition

The existing microphone supports optional OpenAI file transcription in the single
ChatBox, without replacing ZoeVoiceGen TTS, voice conversion, or avatar identity.

## Enable on the trusted local host

Set the following in the Python server's private environment, then restart
ZoeOS using the existing owner-session launch link:

```sh
export ZOEOS_CLOUD_TRANSCRIPTION=1
export ZOEOS_TRANSCRIPTION_MODEL=gpt-transcribe
python run_zoeos.py
```

The server uses its existing OPENAI_API_KEY environment variable. Do not put keys
in browser scripts, tracked files, logs, or the mobile application. OpenAI API
usage may incur separate charges. The cloud path is disabled by default.
For temporary legacy compatibility set ZOEOS_TRANSCRIPTION_MODEL=whisper-1;
OpenAI has announced shutdown of whisper-1 on 2027-02-26. The default uses
gpt-transcribe instead. See https://developers.openai.com/api/docs/guides/speech-to-text.

## Use

Tap the microphone to record; tap again to stop (automatic stop after 60 seconds).
The app sends the bounded recording to OpenAI via the local owner-authorized
server, with English specified. Review the resulting text in the ChatBox and
send it yourself. Audio is not written to disk by this integration, but is sent
to OpenAI for processing under its API data policies. No always-on listening,
live streaming, offline Whisper engine, or speaker identification is included.

When disabled, the original browser recognition remains available. When enabled
but unavailable, the UI reports the failure rather than silently sending audio
to a different recognizer. A configured status means only local configuration
is present, not that credentials, network, or provider availability were tested.

## API

- GET /api/voice/transcription/health: configuration status only.
- POST /api/voice/transcribe: owner-session required; raw audio with supported
  audio Content-Type; max 24,000,000 bytes, no query options. JSON text result or
  sanitized error. Uses a fixed HTTPS provider endpoint, rejects redirects.
- No API key is included in the client or health response.

## Verification

```sh
python -m unittest discover -s tests -p test_transcription.py
node --check zoeos_ui/web/app.js
```

Mock tests exercise the transport and input checks without real credentials.
Owner-session HTTP integration, physical-device microphone acceptance (especially
WKWebView and iPhone), actual API response quality and billing remain separate
verification tasks. Roll back by unsetting ZOEOS_CLOUD_TRANSCRIPTION and
restarting the server.
