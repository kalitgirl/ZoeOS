# RC57 — matched native/ONNX ASR evaluation

Adds an explicit comparative mode to the RC54 evaluation and a CLI
which builds the two fixed local worker commands from reviewed asset
paths and expected digests. Original single-backend mode retains its
existing report contract. Comparative mode isolates each mixture once;
both recognizers receive identical original/isolated waveform snapshots
in fresh subprocesses. Backend order alternates by case to reduce
systematic order bias; no warm-up, randomization, repeated trials or
guarantee of hardware equivalence. The two recognition profiles retain
their RC55/56 decoding differences; this is a comparison of those
profiles, not proof of equivalence of native and exported weights.

After trusted provisioning, run from the repository root:
    python -m modules.ZoeVoiceGen.voxlock_backend_compare corpus/manifest.json corpus/transcripts.json /local/models/voxlock --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST --native-checkpoint /local/models/base.en.pt --native-sha256 WHISPER_DIGEST --whisper-version WHISPER_VERSION --onnx-directory /local/models/whisper-onnx --onnx-manifest /local/reviewed-manifest.json --onnx-manifest-sha256 MANIFEST_DIGEST

Replace placeholders with reviewed actual values. Follow RC47, RC55
and RC56 provisioning requirements. Use a trusted offline environment,
and an externally enforced total timeout; the RC54 in-process
isolation operation is not independently time bounded. ASR subprocess
timeout remains 45 seconds per invocation.

Reports target-present micro-averaged WER and target-absent recognized
word counts for each backend on both audio arms, without transcript
text. Each arm records parent-observed subprocess wall time
(including startup, verification, loading and decoding), worker-reported
model initialization time (including model-library import after
verification), decoding time, and process peak RSS (Linux KiB converted
to bytes; macOS bytes; unavailable on other platforms). RSS is peak
resident memory of that process, not GPU allocation, process-tree
memory or whole-device use. Model-load time includes CPU provider and
generation setup for ONNX. Aggregate wall and decode real-time factors
are total corresponding seconds divided by total audio duration.
Invalid/missing timing metadata or incorrect identity fails the arm.
No aggregate comparison on any failed case. Insufficient category
coverage remains incomplete even if measured rows exist.
Model identity/worker metadata is not independently attested. No
automatic winner, quality threshold, activation, or live-latency claim.

## Executed verification

Local fixture /mnt/data/zoe_rc57 was copied from RC56. Source
compilation succeeded. The initial expanded full suite and first
subprocess-heavy new test run exceeded execution limits; the
comparison fixture was then narrowed to mocked ASR arms for the
eight-case aggregation test, retaining separate real subprocess
metadata validation. Re-ran the final five focused comparison tests
(1.414 seconds) and all 19 RC55/56 worker tests (0.028 seconds).
All 24 passed. No fresh full 82-test pass claimed. The new tests use
mock isolation, real WAV files, deterministic ASR controls and
mock RSS values; they measure contract behavior, not actual model
accuracy or resource use. Exact tested/committed blob hashes:
- voxlock_asr_benchmark.py 9ee25084e360aac6b62890038e41c45a31ae7704
- voxlock_whisper_worker.py 2092714059eaad77826348156ea6927b876c2d35
- voxlock_onnx_whisper_worker.py 51070e894074e059e3e82187cd62baddc97860de
- voxlock_asr_metrics.py 13cba701b2e34956eb593501b7301b7b408b43f7
- voxlock_backend_compare.py 678e6df8215f7d6573fc50317d420ce238336f42
- test_voxlock_backend_compare.py d990b8aa44495281d969fd9846af36e096e73bbb

Whisper, VoxLock, ONNX Runtime, Optimum and Transformers remain absent
locally. Hugging Face DNS lookup failed. No genuine weights, real
inference, real-world WER or model latency/RSS results. No new
dependency install, paid compute, merge, live activation or deployment.
Next: obtain actual model execution on a connected host, or work on
independently verifiable ZoeSpeech functionality while that is blocked.
