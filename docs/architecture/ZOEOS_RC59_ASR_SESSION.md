# RC59 — reusable CPU Whisper session

Adds a research-only batch command with one explicitly provisioned model
load per session. Each WAV is decoded serially using the existing RC55/56
English greedy CPU profiles. Native asset validation mirrors RC55; ONNX
reuses RC56 manifest verification. No VoxLock assets, downloads, cloud
fallback, live routing changes or conversation memory changes.

From repository root, on a trusted offline provisioned host:

    python -m modules.ZoeVoiceGen.voxlock_asr_session native first.wav second.wav --checkpoint /local/base.en.pt --checkpoint-sha256 DIGEST --whisper-version VERSION
    python -m modules.ZoeVoiceGen.voxlock_asr_session onnx first.wav second.wav --directory /local/onnx --manifest /local/manifest.json --manifest-sha256 DIGEST

Use reviewed actual digests and versions. Maximum 64 WAVs per session,
1–30 seconds each, using the existing PCM reader. Model initialization
time includes verification and loading; decode time includes token
normalization, not input reading. Peak RSS is process high-water memory,
not per-request memory. Reports word counts, not transcript text.
No cross-utterance context is provided. A decoder exception invalidates
the session; bad input does not consume a session slot. Close drops the
decoder reference, not a guarantee of immediate allocator reclamation.
The lock serializes calls; cancellation, deadlines and bounded queues
are not implemented. Use an external process timeout. This is a batch
research command, not a streaming or production service.

Six focused lifecycle tests passed locally in 0.003 s using mock
loader, decoder, reader and RSS. Tested blob hashes matched GitHub:
- b945d970ffcfc3dcbac0e21cb57a47a11c922cdf (session)
- 1a3be83efac791f6e7247358ebc6bf0848604227 (tests)

Native/ONNX loader integration, actual audio execution, concurrent
call stress, hosted CI and genuine latency remain unverified. Python
has NumPy and torch, but Whisper, ONNX Runtime, Optimum, Transformers
and VoxLock are absent. No model weights obtained. No fresh full-suite
pass claimed. No paid services, merge or production activation.
Next: bounded worker-process protocol with request deadlines and
restart/cancellation behavior, independently of model availability.
