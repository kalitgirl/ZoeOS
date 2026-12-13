# ZoeSpeech Live Cloud transport

This branch reconciles the older live transport prototype with the current ZoeSpeech parent branch. It preserves the parent JSON API, adaptive endpoint detector, local-first routing and ONNX evaluation work. No cloud fallback from local transcription.

Explicit host opt-in requires all of:
- ZOEOS_TRANSCRIPTION_PROVIDER=cloud
- ZOEOS_CLOUD_TRANSCRIPTION=1
- ZOEOS_CLOUD_LIVE=1
- ZOEOS_ALLOW_PAID_SPEECH=1
- a host-only OPENAI_API_KEY and websocket-client installation.

The owner-authorized JSON endpoints are POST /api/voice/live/cloud/start, append, poll, commit and cancel. Append uses base64 mono PCM16 LE at 24000 Hz with a sequential chunk index. Poll exposes provisional text and a final only after the provider acknowledges the matching committed item. Browser review before send is unchanged. This adapter has one active session, a 90-second expiry, bounded audio and transcript buffers, and no audio persistence.

The older binary-header protocol and cloud_live provider name are superseded by the parent interface. No paid requests or live provider handshake are made as part of this change.

Offline test: python -m unittest discover -s tests -p test_zoespeech_realtime.py
Browser tests: node --test tests/zoespeech_live.test.js

Live provider compatibility, microphone capture, latency, hosted CI and actual model inference remain unverified.
