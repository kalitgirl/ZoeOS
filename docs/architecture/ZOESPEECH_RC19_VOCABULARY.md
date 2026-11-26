# ZoeSpeech RC19 — local vocabulary context

Ordinary local Whisper dictation may explicitly request a bounded
host-configured vocabulary prompt. It is disabled by default:

```sh
export ZOEOS_SPEECH_VOCABULARY=1
export ZOEOS_SPEECH_TERMS="Indus,Pictor,Zoe Rig"
```

Restart the host after changing environment settings. The default glossary
includes ZoeOS, ZoeVoiceGen, ZoeEvolution, ZoeSpeech, ZoeMemory,
ZoeSurfaceCorrect, Live2D, ONNX and Whisper with a British English hint.
Up to twelve comma-separated custom entries are considered (40 characters,
four words each; restricted ASCII characters; case-insensitive deduplication).
An over-1024-character custom setting is ignored.

The ordinary browser live dictation requests this feature when the host
advertises availability. The owner-authorized local WAV route accepts
X-ZoeSpeech-Context: vocabulary. Other values are rejected. Native Whisper
receives initial_prompt only when both the request and host opt-in permit
it. Existing language, task, precision and previous-text conditioning
remain unchanged. ONNX does not receive initial_prompt; the current ONNX
adapter has no implemented vocabulary prompting. Wake recognition and
other existing callers remain on their default unbiased path. No cloud
provider change or new external request.

The browser treats a vocabulary-requested or vocabulary-marked turn as
manual-review-only, without voice-confirmed automatic submission or
prosody model context. This reduces the risk of prompt-induced false
send cues. Vocabulary hints can bias recognition incorrectly and do
not guarantee British spelling or correct project names. No transcript
rewriting, conversation-history injection, acoustic retraining or
automatic vocabulary learning is included.

## Validation

Nine vocabulary policy tests executed locally, all passed. Exact
tested Git blobs:
- zoespeech_vocabulary.py: 502ef6dbd22c2775be277f0683a67fcad3c8d687
- test_zoespeech_vocabulary.py: 0621f0f1f2c0459e86749a15c6c35eb53378127c

Combined staged RC18 subset: 134 Python tests and 45 Node tests
passed (179 total), zero failures or skips. Commands:
- python -m unittest discover -s tests -p 'test_*.py'
- node --test tests/*.test.js

The new tests exercise decoder-option construction, not a loaded
Whisper checkpoint. The changed runtime, server, browser and actual
inference remain untested end-to-end. Earlier mocked dependencies
and synthetic audio are retained in the staged suite. Real speech
recognition, false insertion rate, native macOS and full CI require
validation. No new paid API or external dependency, merge or deployment.
