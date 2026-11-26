# RC69 — reproducible first genuine Whisper smoke inputs

Fresh inspection: PR #422 head 653652115a44545dca25417468fcb8934e5d6059,
draft, mergeable. Actual local checks confirm Python 3.13.5, torch and
NumPy installed; whisper, onnxruntime, optimum, transformers and voxlock
not installed. No standard Whisper/Hugging Face model cache directories.
DNS lookup failed for pypi.org, huggingface.co and
openaipublic.azureedge.net. Desktop Commander reports no devices.

Proposed first native CPU smoke model: OpenAI Whisper tiny.en, selected
for a small English-only diagnostic, not production quality. Upstream
registry and download verification code inspected at
https://github.com/openai/whisper/blob/main/whisper/__init__.py
Expected SHA-256:
d3dd57d32accea0b295c96e26691aa14d8822fac7d9d27d5dc00b4ca2826dd03
Upstream source:
https://openaipublic.azureedge.net/main/whisper/models/d3dd57d32accea0b295c96e26691aa14d8822fac7d9d27d5dc00b4ca2826dd03/tiny.en.pt
This is published expected metadata, not verification of actual bytes.
No weights downloaded, package installed or model executed.

Generated two actual mono 16 kHz PCM16 WAV fixtures locally:
- speech.wav, 3.7455625s, eSpeak 1.48.15 en-gb speed 145, converted
  with FFmpeg 7.1.5, intended text: Hello Zoe. This is a speech
  recognition test.
  SHA-256: 607c36ffa7d143cabeb6fda8aec8b37b2a7eaada0069da5d0a7ec84751f6b02b
- silence.wav, 2s of digital silence.
  SHA-256: 20eaebffe1816e0ffa6f7f854f5ef4ea80d5349faaf0ce1fec1b713e7fde58fa

Both inputs passed actual format, duration, PCM-length and
silence/non-silence assertions. Packaged the WAVs, manifest and
runbook in an external conversation artifact (not repository files):
ZoeOS_RC69_smoke_inputs.zip.
ZIP integrity passed; SHA-256:
77005d3cc6a725efed65991223412ce252527fa6570faa8d8768a1c0698f1dc8

On a trusted connected host with reviewed compatible packages and
verified local assets, run RC58 on speech.wav and silence.wav:
    python -m modules.ZoeVoiceGen.voxlock_asr_smoke native /path/to/speech.wav --checkpoint /local/tiny.en.pt --checkpoint-sha256 d3dd57d32accea0b295c96e26691aa14d8822fac7d9d27d5dc00b4ca2826dd03 --whisper-version VERSION

For ONNX, provision reviewed compatible flat export files and a
manifest per RC56. Use the same two WAVs:
    python -m modules.ZoeVoiceGen.voxlock_asr_smoke onnx /path/to/speech.wav --directory /local/onnx --manifest /local/manifest.json --manifest-sha256 MANIFEST_DIGEST

Replace placeholders, repeat with silence.wav, use offline execution
after provisioning. ONNX assets and compatibility remain unverified.
RC58 is a smoke test, not WER; synthetic speech is not representative
human-voice quality evidence. No regression suite rerun, inference,
new runtime layer, paid job, activation or merge.
