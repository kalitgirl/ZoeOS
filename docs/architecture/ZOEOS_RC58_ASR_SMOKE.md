# RC58 — independent local ASR execution smoke

RC57 requires VoxLock isolation assets before its matched comparison can
run. RC58 exposes either existing Whisper worker independently, using
the RC57 subprocess identity, timeout and performance metadata checks.
No VoxLock model or isolation execution is required. Use trusted,
explicitly provisioned assets per RC55/56 and a local authorised WAV.
From the repository root:

    python -m modules.ZoeVoiceGen.voxlock_asr_smoke native input.wav --checkpoint /local/base.en.pt --checkpoint-sha256 DIGEST --whisper-version VERSION
    python -m modules.ZoeVoiceGen.voxlock_asr_smoke onnx input.wav --directory /local/onnx --manifest /local/manifest.json --manifest-sha256 DIGEST

Replace placeholder digests and versions with reviewed actual values.
Use the same input WAV for both engines. The input must be mono 16 kHz
PCM16, 1–30 seconds. Silence is deliberately not suppressed. The
report contains the exact WAV SHA-256, word count, silence flag,
load/decode/wall timing, RSS and real-time factors; no transcript text.
Exit 0 means the worker returned a valid smoke response, not accuracy
or live readiness; exit 2 means blocked or failed. Failure reporting
is deliberately generic, not a dependency diagnostic. RC57 remains
the paired isolation/WER benchmark. No new dependencies or activation.

Verification: five focused local tests passed (0.013 seconds) using
real WAV inputs and a mocked recognizer; tested source and test blob
hashes matched the committed GitHub files:
- f89caa535a0d0b356726e2efcf736eb5ae3b362d
- 0d34652c02f6ee4ccc93d77543a85cb4fc77d6b0

No fresh full-suite, actual model inference, CLI-to-worker integration
or CI pass claimed. Local Python 3.13.5 has NumPy and torch; whisper,
onnxruntime, optimum, transformers and voxlock are absent. No genuine
model assets were obtained. A trusted provisioned host is still
required. Next execute native and ONNX smoke independently on known
speech and silent WAVs; then run RC57 after isolation provisioning.
No paid compute, live activation or merge.
