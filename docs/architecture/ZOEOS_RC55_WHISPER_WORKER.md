# RC55 — native Whisper intelligibility worker

RC54 now has a concrete local native Whisper command, rather than
requiring the host to author its own ASR adapter. It follows the existing
ZoeSpeech native CPU decoder's English/transcribe/FP32/no previous-text
settings, and fixes temperature at zero for this research profile.
It deliberately does not invoke ZoeSpeech's live pipeline: no isolation
again, speaker filter, memory, vocabulary prompts or prosody. Silent
PCM is passed to Whisper, so target-absent hallucinations can be measured.
The native model is loaded fresh for each ASR invocation. ONNX Whisper
is a separate future evaluation profile, not implemented here.

On a connected trusted host with reviewed openai-whisper installation
and an existing trusted immutable .pt checkpoint, supply the expected
SHA-256 and exact whisper.__version__. Checkpoint hashes are required
and checked before loading; this is not independent provenance,
a sandbox, or protection against concurrent file replacement.
Only use trusted checkpoints and packages (native checkpoint loading
can have security implications). No package or model download is
requested by the worker. Use host-enforced offline execution.

Standalone command:
    python -m modules.ZoeVoiceGen.voxlock_whisper_worker --checkpoint /local/models/base.en.pt --checkpoint-sha256 WHISPER_DIGEST --whisper-version WHISPER_VERSION input.wav

For the RC54 paired evaluation use:
    python -m modules.ZoeVoiceGen.voxlock_asr_benchmark corpus/manifest.json corpus/transcripts.json /local/models/voxlock whisper-cpu-v1-WHISPER_VERSION-WHISPER_DIGEST --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST --asr-command python -m modules.ZoeVoiceGen.voxlock_whisper_worker --checkpoint /local/models/base.en.pt --checkpoint-sha256 WHISPER_DIGEST --whisper-version WHISPER_VERSION

Replace all placeholders with real reviewed values. The identity binds
the fixed decoding profile, expected Whisper version and checkpoint
digest; not the full dependency or hardware environment. RC54 appends
the input path and applies its 45-second ASR subprocess timeout.
This may be insufficient on slow CPUs or large models; no time
measurement or suitability claim. The standalone worker has no hard
timeout. Worker output is JSON with ok/model/text and extra provenance
fields; the benchmark omits text from its aggregate report. Direct
worker invocation emits text to stdout. Python-level model diagnostics
are redirected to stderr; the trusted native code is not sandboxed.
No deterministic guarantee across hardware or package builds.

## Executed checks

Copied RC54 selected exact-source fixture to /mnt/data/zoe_rc55.
Ran:
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 python -m unittest discover -s tests -p 'test_voxlock_*.py' -q

67 tests passed in 13.497 seconds: previous 58 and nine new native
worker contract tests. Real WAV reading, placeholder checkpoint
hashes and mocked Whisper loader/decoder, not trained ASR inference.
Tests cover exact options, silence, wrong hash, missing/symlink
checkpoint, package version, sample rate, result contract, JSON stdout
and invalid identity. The two new committed files match tested blobs:
- voxlock_whisper_worker.py: 3e95ad21c2c8e00160df7eda7484306183a56e0f
- test_voxlock_whisper_worker.py: 238f2fbfb95da24d68a736e7fae1c9a1c7423ba3

Local Python 3.13.5 has NumPy, huggingface_hub and torch, but no whisper,
voxlock, onnxruntime, optimum or transformers. Hugging Face DNS lookup
still fails. Genuine model weights and reviewed expected hashes remain
unavailable. No actual Whisper or isolation inference, quality or
latency measurement, full repository suite, dependency installation,
paid compute, live changes or merge. Next: actual connected-host
inference and paired WER measurement; ONNX ASR profile requires its
own pinned model assets and decoding validation.
