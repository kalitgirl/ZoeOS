# ZoeOS Voice Runtime v0.14

ZoeOS v0.14 connects the canonical **ZoeVoiceGen v1.2** project to Zoe's persistent avatar and the single ChatBox without pretending that a trained voice engine is embedded in the ZoeOS repository. It is integrated on top of the Cognitive Planner component v0.13.0, whose verified-learning proposals remain advisory and non-executable.

## Canonical ZoeVoiceGen model

ZoeVoiceGen remains one project with two complementary generation paths:

1. **Voice Conversion (VC)**, developed first as the primary trainable voice path.
2. **Text to Speech (TTS)** with:
   - native trainable Zoe TTS
   - optional Quick Clone TTS for short authorised references.

Voice isolation is a core preprocessing stage for training and conversion inputs. The intended production pipeline removes noise/music and isolates the target voice, with target-speaker/singer extraction planned to reject unrelated chatter or backing vocals.

v0.14 does not reimplement those ML engines inside the UI. It defines and executes the runtime boundary that lets the real ZoeVoiceGen engine plug into ZoeOS.

## Runtime topology

Normal avatar speech follows:

`Cognitive reply -> browser speech adapter -> /api/voice/tts -> ZoeVoiceGenRunner -> configured ZoeVoiceGen backend -> validated WAV -> browser audio -> avatar speak state`

If the ZoeVoiceGen backend is not healthy, the browser explicitly falls back to its original speech-synthesis voice. The fallback is never labelled as ZoeVoiceGen.

## `ZoeVoiceGenRunner`

`skills/voicegen/runner.py` is the canonical runtime bridge.

It supports two real backend transports.

### Private/local HTTP

Environment:

```text
ZOEVOICEGEN_URL
ZOEVOICEGEN_TOKEN       optional
```

Contract:

```text
GET  <ZOEVOICEGEN_URL>/health
POST <ZOEVOICEGEN_URL>/tts
```

Health responses are JSON. TTS may return either WAV bytes or JSON containing `audio_base64`.

The ZoeOS HTTP bridge deliberately sends Quick Clone reference bytes only to the configured private/local backend. The reference path itself is removed from transmitted metadata.

### Local command

Environment:

```text
ZOEVOICEGEN_COMMAND
```

The command is parsed with `shlex.split()` and run directly with `subprocess.run()` without a shell. ZoeOS appends:

```text
--request <temporary.json> --output <target.wav>
```

A successful backend must exit with code 0 and produce a valid WAV file.

## Health is execution authority

The `voice` skill can be registered while its backend is unavailable. Registration and execution readiness are separate concepts.

`ZoeVoiceGenRunner.health()` returns `ok: false` when:

- no HTTP or command backend is configured
- a configured command is not executable
- a configured HTTP backend cannot pass its health call.

The Cognitive Core `voice` binding uses that health result in the same readiness gate as other skills. An unhealthy voice engine therefore produces a **blocked execution receipt**, never a fabricated audio success.

## Native avatar TTS

The browser-facing endpoint:

```text
POST /api/voice/tts
```

accepts `native_tts` only in v0.14. A successful result includes an artifact ID and URLs for the validated WAV and provenance JSON.

Zoe's ordinary spoken responses prefer this endpoint automatically through `zoeos_ui/web/voice-output.js`.

The existing `SpeechSynthesisUtterance` path is wrapped rather than replaced at the avatar-state level. This preserves Zoe's existing `onstart` / `onend` callbacks, which continue to emit `speak_started` and `speak_finished` semantic events for mouth/body motion.

## iPhone / mobile playback

Generated speech arrives after an asynchronous backend request, which can collide with browser autoplay restrictions.

v0.14 creates one reusable audio element and primes it with a tiny silent WAV on the first real pointer, touch, or keyboard interaction. Generated ZoeVoiceGen WAVs then reuse that channel. If playback still fails, Zoe falls back to browser TTS rather than silently losing speech.

## Quick Clone TTS

Quick Clone exists in the runner contract but is intentionally not exposed through the browser TTS endpoint yet.

Before a Quick Clone request may execute, `ReferenceValidator` requires:

- an explicitly supplied reference
- WAV format at this bridge layer
- 1 to 30 seconds duration
- at least 16 kHz sample rate
- mono or stereo channels
- bounded file size
- parseable non-empty audio.

The browser UI does not yet have the secure file-reference/upload plumbing needed to prove which authorised reference should be used. Therefore browser Quick Clone fails closed rather than guessing a file.

## Voice conversion and isolation

The ChatBox intent router recognizes voice-conversion and voice-isolation requests, but the v0.14 bridge raises `voice_operation_not_connected` for those operations because their production engine transport has not yet been added.

This distinction is intentional. ZoeVoiceGen's canonical design includes those operations, but ZoeOS only reports them as executable when a concrete backend operation exists.

## Output validation

A backend success code is not sufficient. ZoeOS verifies that generated output exists, is larger than a WAV header, parses as WAV, has a positive duration, and reports sample rate and channel count.

A failed backend or invalid WAV removes any partial output before propagating failure.

## Provenance

Every successful output receives:

```text
<artifact_id>.provenance.json
```

The sidecar stores artifact/time metadata, ZoeVoiceGen project/version, operation and mode, voice ID, backend/engine/model identifiers, SHA-256 of spoken text plus character count, optional reference hash/duration, synthetic-marking state, and validated output audio metadata.

Raw TTS text is **not** copied into provenance.

## Ephemeral raw request data

A local-command backend needs the raw text in its temporary request JSON. That request is written only for execution and is deleted in a `finally` block after success or failure.

If a failing backend produced partial audio, that partial file is also removed. This keeps permanent provenance useful without turning it into a transcript archive.

## APIs

```text
GET  /api/voice/health
POST /api/voice/tts
GET  /api/voice/audio?artifact_id=<voice_id>
GET  /api/voice/provenance?artifact_id=<voice_id>
```

`GET /api/cognitive/health` also includes the `voice` execution binding and current voice-output health.

## Browser fallback contract

Browser TTS is allowed because Zoe must remain able to speak when her private voice engine is unavailable. It is a degraded runtime mode, not a fake ZoeVoiceGen result.

The UI displays the active mode as either a ZoeVoiceGen engine/backend or `Browser TTS fallback`.

## Next voice milestones

The runtime boundary is now ready for the actual ML engine. Remaining voice work includes:

- native trainable Zoe TTS backend
- VC inference backend
- voice-isolation preprocessing service
- target-speaker/singer extraction
- safe file-reference/upload plumbing for Quick Clone
- richer phoneme/viseme timing returned with generated audio so the avatar can move beyond generic mouth motion.
