# Local phoneme model candidate

Status: evaluation only; automatic download and activation disabled.

Upstream: https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft
Community export: https://huggingface.co/onnx-community/wav2vec2-lv-60-espeak-cv-ft-ONNX
Candidate revision: c69750f5043e5e1f8a71ab95dd3b98338c280c92
Candidate file: onnx/model_int8.onnx

Both model cards declare Apache-2.0. Verify licence notices, exact revision,
artifact hash and export provenance before activation. No weights bundled.

Reported contract: mono 16 kHz, 392 output classes, nominal 20 ms frame stride.
Do not assume frame origin or input/output signature. Inspect actual graph.
Original preprocessor enables waveform normalization; verify whether export
includes normalization before applying it externally.
Load vocabulary by numeric token ID, verify blank and special token handling.
Current IPA normalizer covers only a subset of labels; measure unknown coverage.

Acceptance gates:
- Verify artifact provenance, hash, licence and local runtime security.
- Confirm supported Intel macOS ONNX Runtime wheel without weakening security.
- Verify graph signature, preprocessing, vocabulary and output timing.
- Compare INT8 against trusted float reference on British English speech.
- Measure cold start, peak RSS, real-time factor and boundary error.
- Verify interruption, silence, unsupported tokens and rig integration.
- Do not enable until validated; no claim of realtime performance.

Alternative reference: https://huggingface.co/KXRM/wav2vec2-lv-60-espeak-cv-ft-onnx
This export reports internal normalization and input named audio; do not
reuse its contract for the community export without verification.
