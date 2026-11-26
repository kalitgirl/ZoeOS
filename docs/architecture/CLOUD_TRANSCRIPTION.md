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
to OpenAI for processing under its API data policies. File mode does not provide always-on listening or speaker identification. See live modes below.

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
via ZoeVoiceGen, domain vocabulary and wake-word detection, improved streaming partial
transcripts, consent-based evaluation corpus and word-error-rate benchmarks,
hardware-specific acceleration and optional model fine-tuning. Never promote
learned changes without held-out evaluation, versioning and rollback. A cloud realtime adapter is now included as an experimental mode below.

## ZoeSpeech Live v0.2

Local live mode is enabled by default when the selected provider is local.
The browser AudioWorklet captures mono PCM without playing the microphone through
speakers. It produces up to four-second independent WAV windows, with a basic
energy/silence gate and early endpoint on a pause. The owner-authorized
/api/voice/live/local endpoint validates each window and calls only the local
engine. The ChatBox receives recognized segments during capture; inference is
sequential, bounded, and stops visibly if the device cannot keep up.
Set ZOEOS_LOCAL_LIVE=0 to use the original local record-then-transcribe mode.

Cloud realtime is separately opt-in:

```sh
python -m pip install websocket-client
export ZOEOS_TRANSCRIPTION_PROVIDER=cloud
export ZOEOS_CLOUD_TRANSCRIPTION=1
export ZOEOS_CLOUD_LIVE=1
python run_zoeos.py
```

Use the existing private OPENAI_API_KEY. This mode streams 24 kHz mono PCM
in half-second packets through authenticated local HTTP endpoints to one
server-side WebSocket at the documented OpenAI realtime transcription endpoint.
The provider receives audio while recording, emits interim deltas to Zoe's speech
bubble, and returns a committed final transcript to the ChatBox when stopped.
A single manual commit per capture is used in this baseline; local turn
detection and continuous conversational turns remain future work. The server
holds the key and uses a 90-second session expiry and bounded audio budget.
Browser capture stops automatically within about one minute. Both modes
require a deliberate microphone gesture and review before sending; neither is
an always-on assistant or full-duplex conversation. Cloud live may incur usage
charges and audio is processed by OpenAI. Local live never uses the cloud.
If live recognition fails, no silent provider fallback occurs.

Tests:
```sh
python -m unittest discover -s tests -p test_transcription.py
node --test tests/zoespeech_live.test.js
node --check zoeos_ui/web/app.js
```

The local mode is rolling window inference, not native token-level streaming;
word boundaries, CPU latency, quiet speech and noise sensitivity require real
evaluation. Cloud session authentication, microphone permissions, provider
event timing, and iPhone/WKWebView compatibility remain unverified.
Reference: https://developers.openai.com/api/docs/guides/realtime-transcription.


## Conversation mode (v0.4 candidate)

Select the circular-arrow button next to the microphone to enable the opt-in
review-and-resume loop. It requires configured local live or cloud live input.
After a speech pause the microphone stops. Review and send recognised text;
Zoe speaks using the existing ZoeVoiceGen or browser fallback, then listening
resumes after a short 350 ms delay. No automatic submission is enabled.
The microphone button interrupts Zoe's playback on deliberate tap. The
conversation toggle or hiding the page disables automatic listening.
The microphone is not deliberately open during Zoe's reply or synthesis.
This is half-duplex turn-taking, not verified acoustic echo cancellation,
automatic spoken interruption, or full-duplex voice chat.

Offline controller test:
```sh
node --test tests/zoespeech_conversation.test.js tests/zoespeech_live.test.js
```
Physical-device permissions, autoplay, and repeated turn latency still require
acceptance testing. No speech is saved or used for training by this controller.


## Voice-confirmed send (v0.5 candidate)

Enable conversation mode, then separately enable the checkmark beside the
microphone. Say a complete request ending with "Zoe send", for example
"What is the weather, Zoe send." Only a successful final recognition turn
with this exact terminal cue and an unchanged, initially empty draft can
submit through the ordinary ChatBox. Attachments and slash commands remain
manual. Cancellation, partial recognition, errors, and changed drafts are
not submitted automatically. Disabling conversation or hiding the page
clears the voice-confirmation opt-in. Existing skill permission and approval
requirements remain in force.

The microphone is closed during generated speech. The microphone button
can interrupt playback, but acoustic interruption and simultaneous capture
remain future work; do not describe this as full duplex. Recognition errors
can still misinterpret a cue, so this mode is optional and off by default.


## Experimental acoustic interruption (v0.6 candidate)

Enable conversation mode, then optionally enable the diamond control **while
using headphones**. During actual ZoeVoiceGen/browser speech playback, a
separate AudioWorklet analyses microphone energy locally. It requests browser
echo cancellation and rejects startup if the microphone does not report that
echo cancellation is enabled. It calibrates against residual noise during
the first 650 ms, then looks for 350 ms of sustained energy above an adaptive
threshold. A trigger cancels Zoe's playback, stops the monitor and allows
ordinary conversation capture to resume. A button interruption remains
available.

This is an experimental energy detector, not speaker identification, a
speech classifier or verified echo cancellation. Background speech, music
and speaker leakage can cause false interruptions; quiet speech may be
missed. The initial interruption audio is not transcribed or retained:
continue speaking when the listening state resumes. The monitor never
uploads audio or submits a command, expires after 60 seconds, and is
cancelled on playback completion, opt-out, page hiding and stale playback
revisions. Browser microphone permissions and device audio behaviour need
physical testing; no full-duplex or owner-voice authentication claim is made.

```sh
node --test tests/zoespeech_barge_in.test.js tests/zoespeech_conversation.test.js
```


## Optional reference-speaker filtering (v0.7 candidate)

Local Whisper can now optionally compare decoded audio with a single
consented speaker reference before transcription. The initial backend uses
the Resemblyzer voice encoder, separately provisioned by the owner:
https://github.com/resemble-ai/Resemblyzer

Install the optional `resemblyzer` package in the host Python environment
and obtain its trusted pretrained checkpoint. Set these only in private
server configuration, never in repository files:

```sh
export ZOEOS_TRANSCRIPTION_PROVIDER=local
export ZOEOS_SPEAKER_FILTER=1
export ZOEOS_SPEAKER_REFERENCE=/private/consented-reference.wav
export ZOEOS_SPEAKER_WEIGHTS=/private/trusted-pretrained.pt
export ZOEOS_SPEAKER_THRESHOLD=0.80
```

The reference must contain 5–30 seconds of clean, single-speaker speech
in mono 16 kHz PCM16 WAV. Only use a recording with the speaker's explicit
permission. The reference embedding is cached in process memory, not
stored as a separate artefact. Keep the original recording private; remove
the settings and restart to discard the cache. The filter never uploads
the reference and is not applied to cloud recognition.

The 0.80 cosine threshold is an initial engineering choice, not a calibrated
accuracy level or probability. Unmatched, too-short, and invalid windows
are rejected rather than passed to Whisper; if a live window fails the
current turn stops without automatic submission. This can reject valid
short commands or changeable voices, and mixed speech is not separated.
This is neither authentication nor liveness detection and does not grant
permissions. No identification of unknown speakers is attempted. Future
work: consent-based evaluation of false matches and false rejections,
target-speaker extraction through ZoeVoiceGen, and low-latency buffered
speaker analysis. Real embeddings, quality and latency remain unverified.

```sh
python -m unittest discover -s tests -p test_zoespeech_speaker.py
```


## Local wake activation (v0.8 candidate)

Select the Z button beside the ChatBox microphone to arm a visible, bounded
wake-listening session. Say "Hey Zoe" as a standalone phrase and wait for
the ordinary conversation listening indicator before giving a request.
The detector also accepts "Hi Zoe" and the common spelling "Zoey".
It uses the existing local Whisper live windows, with no cloud fallback,
and requires the local live engine to be configured. Non-matching text
is not inserted into ChatBox or submitted to the Cognitive Core.
A match only opens conversation mode; it does not grant permissions
or enable spoken submission, which has its own opt-in.

The session captures at most 60 seconds of audio and disarms after completion,
manual stop, chat submission, Zoe speech or page hiding. Local inference may
take longer than capture itself. It does not run outside the foreground
page, automatically rearm, preserve following command audio, or provide a
trained low-power keyword model. Whisper latency and false activations must
be measured on real hardware. Speaker filtering may reject short wake phrases.
The next stage should use a dedicated locally trained keyword detector and
bounded in-memory pre-roll with explicit consent.

```sh
node --test tests/zoespeech_wake.test.js
```


## Dedicated wake keyword backend (v0.9 candidate)

The optional openWakeWord backend runs a custom binary keyword classifier
on 16 kHz mono PCM, using 80 ms model frames and 320 ms browser packets.
It avoids Whisper transcription during wake monitoring. Provision trusted
compatible ONNX models before enabling:

```sh
python -m pip install openwakeword onnxruntime
export ZOEOS_WAKE_BACKEND=keyword
export ZOEOS_WAKE_MODELS=/private/zoespeech/wake
export ZOEOS_WAKE_THRESHOLD=0.65
```

The directory must contain a separately trained `hey_zoe.onnx` binary
classifier and compatible `melspectrogram.onnx` and `embedding_model.onnx`
feature models. See https://github.com/dscripka/openWakeWord for the
training and inference framework. No custom model weights are included.
No runtime model downloads or automatic fallback to Whisper are intended.
Set ZOEOS_WAKE_BACKEND=whisper to explicitly return to the older detector.

The Z control starts a five-minute foreground session, with a server-side
310-second expiry. The first 12 frames are ignored for warmup; two
consecutive scores >= the configured threshold trigger wake. This is an
uncalibrated decision rule, not a measured probability. A trigger opens
the existing local conversation mode; there is no command pre-roll.
The detector does not identify the speaker or apply the reference-speaker
filter to wake audio. Command recognition can still use that filter.
Only local ZoeOS host requests are used; no audio files are written.
Session cancellation or expiry discards model audio history. Do not expose
the local host to untrusted networks.

```sh
python -m unittest discover -s tests -p test_zoespeech_keyword.py
node --test tests/zoespeech_keyword.test.js tests/zoespeech_wake.test.js
```

Training, measured false accept/reject rates, real-device latency and CPU
usage, and Apple host dependency compatibility remain unverified.


## Custom wake training (v0.9.1 candidate)

The offline baseline trainer uses openWakeWord's two frozen feature networks
and a regularised logistic classifier with a static ONNX input of [1,16,96]
and sigmoid score [1,1]. The classifier is Zoe-specific; the frontend is
reused, not newly trained. No paid API or runtime model download is required.
Provision trusted, compatible frontend models, review the upstream model/data
licences and keep all training assets out of Git.

Optional free synthetic training data (not validation):
```sh
python -m zoeos_integration.zoespeech_wake_samples --output /private/wake/synthetic
```
Requires local espeak-ng and ffmpeg. Generates variations of "Hey Zoe" and
near-miss negative phrases using English voices, pitch and speed. These are
robotic synthetic voices, not a substitute for real British speakers.

Create a private CSV with columns path,label,split,group,consent.
Paths are relative to the manifest directory; labels positive/negative;
splits train/test; consent yes; group is a pseudonymous recording source.
All derivatives of a speaker or recording source must share a group.
Copy the synthetic rows with adjusted relative paths, add consented real
training speech and a genuinely independent test set. Include negative
background speech, music, similar phrases, and consented/owned ZoeVoiceGen
playback. Positives should be tightly trimmed to <=2 seconds; all audio
must be mono 16 kHz PCM16 WAV. The test corpus should be held out from any
threshold tuning; create a new independent evaluation set if tuning occurs.

```sh
python -m pip install openwakeword onnxruntime onnx scikit-learn numpy
python -m zoeos_integration.zoespeech_wake_train --manifest /private/wake/manifest.csv --frontend /private/wake/frontend --output /private/wake/candidate-001
```

The output directory must not exist. Training creates hey_zoe.onnx and
evaluation.json, checks ONNX score parity against the trained classifier,
and measures the runtime's actual two-score wake gate on held-out recordings
at thresholds 0.50/0.65/0.80/0.90. Report includes clip-level false activation,
false rejection and real-time factor; it does not estimate false alarms
per hour or certify device latency. No model is automatically installed
or activated. Review the candidate before copying it to the runtime model
directory along with its matching frontend. No actual training run or
real-audio accuracy is claimed by this commit.

```sh
python -m unittest discover -s tests -p test_zoespeech_wake_train.py
```
