# ZoeOS cloud speech recognition

The existing microphone supports optional local ZoeSpeech or OpenAI file transcription in the single
ChatBox, without replacing ZoeVoiceGen TTS, voice conversion, or avatar identity.

## Enable on the trusted local host

Set the following in the Python server's private environment, then restart
ZoeOS using the existing owner-session launch link:

```sh
export ZOEOS_TRANSCRIPTION_PROVIDER=cloud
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

When disabled (or provider=browser), the original browser recognition remains available. When enabled
but unavailable, the UI reports the failure rather than silently sending audio
to a different recognizer. Local mode never sends audio to OpenAI. A configured status means only local configuration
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
verification tasks. Roll back by setting ZOEOS_TRANSCRIPTION_PROVIDER=browser and restarting the server.

## ZoeSpeech Local v0.1.0

ZoeSpeech is our independent integration layer on the open-source Whisper
inference code and MIT-licensed weights, not a fork of the proprietary cloud
successor. Upstream: https://github.com/openai/whisper and
https://github.com/openai/whisper/blob/main/LICENSE (Copyright 2022 OpenAI).
The optional Python dependency is pinned to openai-whisper==20250625.
Keep upstream copyright and MIT notices with any redistributed source or weights.

Install in the ZoeOS server's Python environment and provision FFmpeg separately.
On a trusted host with network access, download the approved upstream checkpoint
once using the upstream loader (it checks the published checksum):

```sh
python -m pip install openai-whisper==20250625
python -c "import whisper; whisper.load_model('base.en', device='cpu')"
export ZOEOS_TRANSCRIPTION_PROVIDER=local
export ZOEOS_LOCAL_WHISPER_MODEL=base.en
python run_zoeos.py
```

After provisioning, local inference requires no OpenAI API key or cloud calls.
Only load trusted upstream checkpoints: PyTorch checkpoints are executable
deserialization inputs. CPU is the initial compatibility baseline; local
throughput and quality are not benchmarked. The browser still needs a secure
context and permission to record. Non-streamable audio containers may require
a future bounded staging decoder; this initial decoder uses pipes only.

Development roadmap (not implemented): local VAD and endpointing, audio isolation
via ZoeVoiceGen, domain vocabulary and wake-word detection, streaming partial
transcripts, consent-based evaluation corpus and word-error-rate benchmarks,
hardware-specific acceleration and optional model fine-tuning. Never promote
learned changes without held-out evaluation, versioning and rollback. A cloud
realtime adapter using gpt-live-transcribe is a separate future milestone.
