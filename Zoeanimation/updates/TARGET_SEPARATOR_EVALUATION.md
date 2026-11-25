# Target speaker extraction evaluation

Status: disabled pending model review and measured validation.

Candidates for investigation (not approved):
- VoiceFilter: target-conditioned extraction architecture; inspect available implementation and weight licences separately.
- SpEx+: target-conditioned extraction using reference speech; may require a different conditioning contract than ECAPA embeddings.
- SepFormer and Conv-TasNet: blind separation baselines; require separate speaker matching and abstention, not direct substitutes for a conditioned separator.

Do not assume that architecture publication grants rights to checkpoints.
Require exact upstream URL, immutable revision, weight and code licences,
training provenance review, artifact SHA-256 and verified ONNX tensor contract.
Do not download or execute automatically.

Evaluation:
- Use synthetic mixtures of consented or appropriately licensed speech.
- Compare target-only, interferer-only, overlapping, silence and music cases.
- Measure SI-SDR improvement, target distortion, interferer leakage,
  transcription error and speaker matching error.
- Compare float and quantized exports before approving quantization.
- Measure real-time factor, end-to-end latency and peak RSS on Intel Mac.
- Require abstention on ambiguous or missing target evidence.
- Preserve original audio when extraction is unavailable; do not label it isolated.
- Keep extracted audio and embeddings session-local by default.
- Do not use similarity scores as authentication.

No model is selected for production. No new runtime dependencies or paid services.
