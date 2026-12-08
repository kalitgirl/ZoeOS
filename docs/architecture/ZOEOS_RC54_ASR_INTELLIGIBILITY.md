# RC54 — paired speech intelligibility benchmark

The trained-model execution blocker persists. Rather than extend the live
runtime, this stage fills the previously identified ASR evaluation gap.
voxlock_asr_benchmark.py runs the RC46 candidate on each RC53 manifest
case, then invokes the same explicitly configured trusted ASR command
on the original mixture and the isolated output.

Example on a connected host with reviewed assets and an ASR worker:
    python -m modules.ZoeVoiceGen.voxlock_asr_benchmark corpus/manifest.json corpus/transcripts.json /local/models/voxlock ASR_MODEL_ID --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST --asr-command python /local/reviewed_asr_worker.py

The ASR command receives one appended local WAV path and must emit a
JSON object with ok=true, model matching ASR_MODEL_ID, and text as a
string. A real ASR worker and checkpoint must be supplied; none is
installed by this module. Use the same reviewed checkpoint, decoding
parameters and deterministic settings for both arms. The isolated and
mixture WAVs are copied to separate temporary folders under the same
filename input.wav. Clean reference audio and expected words are not
passed as worker arguments. This is not a sandbox; a trusted worker
could access other host files. ASR calls have a 45-second timeout each;
the in-process isolation call has no independent hard timeout, so run
the whole benchmark under an appropriate external process timeout.
No automatic download, cloud fallback or API requests.

The manifest is bounded to 16 cases and 120 seconds; checks include
exact case/transcript mapping, distinct mixtures, aligned PCM,
non-silent enrolment and explicit target-absent silence. Word error
rate uses NFKC, casefold, punctuation removal, normalized apostrophes
and token edit distance. WER is micro-averaged across target-present
reference words; insertions may cause WER greater than one. The
target-absent cases are reported separately as recognized word counts
(no division by zero). A complete measured report requires at least
two cases per category and no failed cases. No quality threshold or
automatic readiness approval is implied. Reports omit transcript
text and include input/output fingerprints and model hash identifiers;
ASR worker identity and checkpoint are not independently attested.
Repeated synthetic voices/sentences are diagnostic, not independent
real-world evaluation.

## Executed checks

Fresh selected fixture /mnt/data/zoe_rc54, copied from RC51.
All twelve source/test files were checked against committed blob hashes.
Ran:
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 python -m unittest discover -s tests -p 'test_voxlock_*.py' -q

58 tests passed in 14.090 seconds, including eight new cases. Uses the
actual RC46 candidate with mock VoxLock, real WAVs and a real subprocess
running a deterministic test recognizer based on a PCM sample. It is
not a speech recognition model. The artificial positive control yields
mixture WER 1.0, isolated WER 0.0, and absent-word count 2 versus 0;
these are test expectations, NOT trained-model performance.
All eight RC53 corpus cases passed audio/transcript preflight in a
separate check with model verification mocked and candidate execution
deliberately blocked; all were correctly recorded as failed without
a summary. No inference performed on the actual corpus.

New exact committed and tested blobs:
- voxlock_asr_benchmark.py: 2e11f7f7489e22b56475897aa79d6f77243897a6
- test_voxlock_asr_benchmark.py: 15314666eb9027642d6dbe3dec23e0a5a1d5fac4

At RC53 head 5997b6e35519ec90f68b39ba72f3e41d2e758d41,
14 hosted workflows failed; desktop connector had no connected
devices. Local DNS for Hugging Face, PyPI and GitHub failed.
VoxLock, ONNX Runtime and local Whisper packages/weights unavailable.
No genuine isolation or ASR inference, full repository testing,
paid remote execution, new dependencies or production activation.
The existing RC51 offline workflow's test glob includes these tests.
