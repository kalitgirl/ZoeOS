# RC46 — VoxLock ONNX research candidate

Candidate: VoxLock 1.3.1, ONNX v2 INT8, explicit enrollment and one CPU
thread. Upstream describes a two-stage, recurrent target-speaker extractor,
not ordinary denoising. Inspected public core.py blob
d6f1e99a9d3e2f0d5804b714e230966df9d93952, which documents the explicit
model_dir argument and isolate(audio, sample=...) API. Its model revision
constant is 2413b292bc2c337bfc19a9802aaf3e011e68e9c4. Upstream source:
https://github.com/arbazsiddiqui/voxlock
https://huggingface.co/arbazsiddiqui/voxlock/tree/2413b292bc2c337bfc19a9802aaf3e011e68e9c4/onnx/v2
Review upstream code/model licensing, dependencies and provenance before
provisioning; upstream reports Apache-2.0.

The new candidate is compatible with the RC45 offline benchmark request
contract. It requires an explicitly provisioned local directory containing
enroll.onnx and chunk_int8.onnx, plus independently trusted expected
SHA-256 digests for both files. It checks these before initializing the
engine; no automatic download or alternate precision fallback is intended.
Use an immutable, trusted model directory and reviewed package installation;
hash comparison alone does not authenticate model provenance, protect
against concurrent file replacement, or sandbox a third-party library.
Only version 1.3.1 and CPU-only session provider lists are accepted.
The 1–30 second mixture and separate 5–30 second enrollment must be
non-silent mono PCM16 at 16 kHz. Output must be finite, length-preserving
floating-point samples in [-1,1]; silent output is allowed for target
absence. Overload is rejected rather than silently clipped. Output creation
is exclusive. The health response deliberately advertises no runtime
readiness even when model files match. RC44 is unchanged.

After explicitly provisioning reviewed assets and the compatible CPU
runtime, benchmark with:
    python -m modules.ZoeVoiceGen.isolation_validation manifest.json voxlock-v2-int8 -- python -m modules.ZoeVoiceGen.voxlock_candidate --model-dir /local/models/voxlock --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST

Replace the digest placeholders with independently trusted values. The
RC45 worker timeout remains 45 seconds. Do not use private recordings
without authorization. A future revision should bind actual model digests
to the RC45 report, measure WER and real-time factors on held-out cases,
and independently validate offline execution before considering live use.

## Executed checks

Ten focused unittest cases passed in /mnt/data/zoe_rc46
(0.059 seconds). They use NumPy, real temporary WAV files, synthetic
placeholder model files and a mocked VoxLock engine. Both tested files
match committed Git blobs:
- voxlock_candidate.py: 3ef0f234286c92c88414f57d405016dc5a869162
- test_voxlock_candidate.py: d22259124b634080597fd99837ebca4c57d2ea68

No VoxLock weights, sherpa-onnx, ONNX Runtime or ONNX package were
available in this session. An attempted HEAD request to the pinned
Hugging Face model URL failed DNS resolution. No model weights were
downloaded, no dependencies installed, and no genuine inference or
performance/accuracy measurement was executed. The previous full
fixture was unavailable; no cumulative test count claimed. No change
to release pointer, production readiness, live configuration or merge.
