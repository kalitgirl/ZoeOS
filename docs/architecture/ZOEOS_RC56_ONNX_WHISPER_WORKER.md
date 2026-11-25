# RC56 — ONNX Whisper evaluation worker

Adds a separate CPU research profile for RC54 using the existing
zoeos_integration.zoespeech_onnx.OnnxWhisper adapter (unchanged,
blob 82ca39cb723efbadaf96d965bc6f785620ba0b30). It reuses the
adapter's English transcription path, local-only loading, no remote
custom code, no export, no decoder cache and 256-new-token limit.
The research worker checks CPU-only providers on encoder and decoder
sessions and sets greedy generation (do_sample=False, num_beams=1,
num_return_sequences=1). This is a separate profile from RC55 native
Whisper; other generation settings come from the pinned model config.
No guarantee of identical native/ONNX output or determinism across
hardware. The expected Optimum session attributes require confirmation
with the actual installed package versions.

Trusted flat model directory and an external JSON manifest are required.
Manifest schema_version=1, files maps every basename to an independently
reviewed SHA-256; packages maps numpy, onnxruntime, transformers, optimum
and optimum-onnx to exact installed distribution versions. Required
files: config.json, preprocessor_config.json, encoder_model.onnx,
decoder_model.onnx. Include all tokenizer/config/external tensor files.
No unlisted files, subdirectories or symlinks; at most 64 files and 8
GiB total. The expected hash of the manifest itself is supplied
explicitly. Model identity is whisper-onnx-cpu-v1-MANIFEST_DIGEST.
This pins the supplied assets and selected package versions, not full
transitive dependencies, package bytes, hardware, or model provenance.
Use reviewed immutable trusted models and an externally enforced offline
environment. This is not a sandbox or protection against concurrent file
replacement; ONNX graph external-data references are not independently
audited here. No automatic model downloads or installation.

Standalone command (replace placeholders with reviewed values):
    python -m modules.ZoeVoiceGen.voxlock_onnx_whisper_worker --directory /local/models/whisper-onnx --manifest /local/reviewed-manifest.json --manifest-sha256 MANIFEST_DIGEST input.wav

For paired evaluation:
    python -m modules.ZoeVoiceGen.voxlock_asr_benchmark corpus/manifest.json corpus/transcripts.json /local/models/voxlock whisper-onnx-cpu-v1-MANIFEST_DIGEST --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST --asr-command python -m modules.ZoeVoiceGen.voxlock_onnx_whisper_worker --directory /local/models/whisper-onnx --manifest /local/reviewed-manifest.json --manifest-sha256 MANIFEST_DIGEST

RC54 appends the audio path, applies a 45-second subprocess timeout,
and omits transcript text from its aggregate report. The worker itself
has no independent timeout and direct invocation emits transcript text.
Silence reaches the decoder rather than being suppressed. No vocabulary,
memory, speaker filtering or repeated isolation. No live readiness changes.

## Executed checks

Copied RC55 selected fixture into /mnt/data/zoe_rc56 and added the exact
unchanged ZoeSpeech ONNX adapter, matching repository blob above.
Executed:
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 python -m unittest discover -s tests -p 'test_voxlock_*.py' -q

77 tests passed in 14.341 seconds: previous 67 and ten new worker
contract tests. Actual WAV processing, real file checksum validation,
placeholder model files, mocked package version lookups and mocked ONNX
adapter. Checks cover complete asset set, manifest and file digests,
external tensor file tampering, symlinks, versions, CPU providers,
greedy options, silent audio, wrong sample rate, invalid response and
size bound. The exact new tested and committed blobs:
- voxlock_onnx_whisper_worker.py: 22b33989c45cb79c3c53e3fd5d2561fd807510a4
- test_voxlock_onnx_whisper_worker.py: 450992eaaf89a8933cb7a4e5262be8c81c828150

Local Python 3.13.5 has NumPy and huggingface_hub, but not whisper,
voxlock, onnxruntime, onnx, optimum or transformers. DNS lookup for
huggingface.co returned no address. Genuine weights and reviewed
manifest hashes remain unavailable. No real native or ONNX ASR,
isolation inference, quality/latency measurements, full-repo testing,
dependency installs, paid compute, merge or deployment.
Next: obtain connected execution and run matched native/ONNX and
isolation evaluation rather than treating mock tests as performance.
