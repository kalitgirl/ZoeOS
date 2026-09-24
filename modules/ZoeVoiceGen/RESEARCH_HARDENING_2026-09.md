# ZoeVoiceGen research hardening: 2026-09

This note turns current research into bounded experiments. It does **not** replace ZoeVoiceGen v1.3 or claim production quality.

## Test 1 — provenance is independent evidence

Do not train a synthetic-speech/deepfake classifier where watermark presence is correlated only with synthetic examples. Build a 2x2 evaluation set:

| speech origin | unmarked | marked |
|---|---:|---:|
| authentic/authorised recordings | required | required |
| ZoeVoiceGen-generated | required | required |

Report performance separately for all four cells. Provenance metadata and watermark detection are separate signals from any deepfake classifier.

Acceptance: marking or stripping a mark must not by itself flip an otherwise identical classifier decision.

## Test 2 — self-VC watermark robustness

For each supported marking backend, generate a marked sample, pass it through same-speaker/self voice conversion, and measure mark recovery plus audio quality. Also test resampling, lossy encoding, additive noise and the normal ZoeVoiceGen isolation/cleanup path.

Acceptance: record recovery/error rates by transformation. Never describe a mark as robust unless the tested VC path supports that claim.

## Test 3 — target/source identity leakage

For authorised evaluation speakers, measure speaker-embedding similarity among source, target/reference and converted output. Run the same evaluation across any supported VC families/backends.

Acceptance: provenance records the backend/family and evaluation configuration. Treat residual source identity as a privacy/security measurement, not as proof of anonymity.

## Test 4 — isolation/TSE benchmark

Keep cleanup, music separation and overlapping-speaker target extraction as distinct operations. For mixtures with known clean references, report SI-SDR improvement (or the backend's documented separation metric), speaker similarity to the requested target, intelligibility, and failure cases.

Acceptance: target-speaker extraction is advertised ready only when the configured backend passes the project's threshold suite.

## Test 5 — TTS/VC manipulation matrix

Maintain a small regression corpus spanning native TTS, Quick Clone TTS, VC and partial/edited audio when those operations are available. Evaluate provenance verification and any detector independently across manipulation type.

## Provenance schema direction

Generated artifacts should retain the existing SHA-256 sidecar and add explicit fields for provenance schema/version, generator operation, backend identity/family when known, marking state, and a warning that a watermark is not equivalent to authenticity or deepfake classification.

Future interoperability experiment: export an additional C2PA/Content Credentials manifest while retaining the local JSON sidecar as the deterministic ZoeOS record.

## Research basis

- Zhang et al., *Expose Your Disguise: Recovering Source Speaker Identity From Voice Conversion* (2026): motivates source/target leakage and VC-family evaluation.
- Özer et al., *Self Voice Conversion as an Attack against Neural Audio Watermarking* (2026): motivates the self-VC robustness test.
- Müller & Debus, *The Watermark Shortcut: How Provenance Marking Sabotages Audio Deepfake Detection* (2026): motivates the balanced 2x2 marking matrix and separation of provenance from detection.
- C2PA Technical Specification, introduction and guiding principles: motivates an interoperable Content Credentials experiment in addition to ZoeVoiceGen's deterministic local sidecar. See the versioned primary-source reference in `research/README.md`; no unverified July 2026 release claim is needed.

## Executable implementation

The five measurement paths now live in `research_eval.py`; usage, evidence
formats, limitations and primary-source links are in `research/README.md`.
The committed shortcut fixture is deliberately failing and is not model evidence.
`studio/provenance.py` builds/verifies versioned, explicitly unsigned records and
is wired into selected-profile conversion without changing the v1.3 archive.

Fast verification remains:

```sh
python -m unittest discover -s tests -p 'test_zoevoicegen_studio*.py' -v
```

These are executable calculations and regression contracts, not completed
model-quality experiments. Real backend observations remain necessary. The
proposed C2PA exporter has not been implemented.
