# ZoeSpeech v0.9.9 — real-speech collection and evaluation

All recordings remain on the user's local machine. No voice recordings or
personal identifiers should be committed to Git, sent to a cloud provider or
reused without permission. The collector requires explicit consent and a
second save confirmation. Use a pseudonymous group per speaker or recording
source; all derivatives share that group. The private directory must have
0700 permissions and be outside any Git checkout. WAV and manifest files are
created with restricted permissions. Import or record only material you own
or have permission to use.

## Record a training example

Use the local ZoeOS Python environment. For direct microphone recording install
sounddevice (may require PortAudio); importing WAVs needs only Python.
Run one example per invocation; say "Hey Zoe" during a two-second recording.
The microphone is off until Enter is pressed, and the clip is discarded
unless explicitly saved.

```sh
python -m pip install sounddevice
python -m zoeos_integration.zoespeech_wake_collect --root "$HOME/.local/share/zoespeech/corpus" --label positive --split train --group speaker_001 --consent --record-seconds 2
```

Use --wav /path/to/clip.wav instead of --record-seconds to import existing
16 kHz mono signed PCM16. Positives must be tightly trimmed to 0.5–2 seconds.
Negatives may be up to 300 seconds. For example, collect "Hey Joey", "Hey Joe",
"Hey Chloe", ordinary conversation, consented music and Zoe's playback.
Keep separate speakers/source groups for testing. Start with 10 or more
consenting speakers, each contributing 20–30 varied positives and at least
as many difficult negatives. These are collection targets, not accomplished
data or guarantees of performance. For long-form tests, aim for several
hours of independent negative audio; annotate genuine wake phrases with
start/end seconds. Include quiet rooms, fan noise, music, echo, different
distance and speaking styles. Do not deliberately record unsuspecting people.

## Evaluate a continuous test recording

Keep a private JSON manifest beside the test WAVs. Example only:

```json
[
  {"path":"test_room_001.wav","split":"test","group":"speaker_101","consent":"yes","events":[[2.1,3.0],[12.4,13.3]]},
  {"path":"negative_room_002.wav","split":"test","group":"source_102","consent":"yes","events":[]}
]
```

Use the training manifest from the exact model's training corpus, including
all training sources. Do not tune on this test set. The script rejects
identical PCM and shared declared groups between train and test, but cannot
detect all transformed/embedded duplicates or prove true speaker independence.

```sh
python -m zoeos_integration.zoespeech_wake_evaluate --manifest /private/test/streams.json --training-manifest /private/corpus/manifest.csv --model /private/models/hey_zoe_temporal.onnx --kind temporal --engine ort --threshold 0.395 --output /private/test/temporal_report.json
```

Install onnxruntime, numpy and scipy for ORT; alternatively use --engine opencv
with opencv-python-headless. Compare the original baseline by specifying
--kind mfcc --threshold 0.345 and its model file. Both use the same offline
endpoint algorithm and event matching. Output contains aggregate recall,
false activations per recorded hour, median end-relative delay and real-time
factor. Negative-only sets report null recall. It is candidate-only,
not end-to-end microphone or Whisper-confirmed system validation. No model
is installed or promoted by the evaluator.

Tests:
```sh
python -m unittest discover -s tests -p test_zoespeech_wake_corpus.py
```

No real recordings have been collected or actual new model trained by this
change. Tests are added but repository CI and actual microphone capture
remain unverified. If a collection process is interrupted and leaves a
.collect.lock file, confirm no other collector is running before removing
the stale lock; review orphaned WAV files manually.
