# ZoeVoiceGen research evaluation v1

This is an offline measurement harness and a bounded Studio provenance update.
It does not install, download, train or select a new production model. The pinned
ZoeVoiceGen v1.3 archive and runtime readiness gates are unchanged.

## Run

From the repository root, with Python 3.11 or newer:

```sh
python -m unittest discover -s tests -p 'test_zoevoicegen_studio*.py' -v
python -m modules.ZoeVoiceGen.research_eval modules/ZoeVoiceGen/research/shortcut_fixture.json
```

The second command deliberately returns **4**: its hand-written fixture detector
uses watermark presence as its only feature, so the shortcut check must fail.
These are test observations, not measurements of a real detector or voice model.

For recorded experiments, use the same JSON layout with real measurements and
explicit backend identities/revisions. Each section has `context` and `cases`.
Omit sections that have not been run; do not fill missing measurements with zero.
The report includes the canonical input SHA-256, backend context, explicit
`not_run`/`incomplete` states and `production_ready: false`.

Exit codes: **0** means all sections have measurements with no explicit failed
check, not production quality; **2** means malformed input; **3** means missing
or incomplete evidence; **4** means a measured check failed. No exit code can
promote a model or alter runtime permissions.

## Five experiments

| Section | Required context roles | Measurements |
| --- | --- | --- |
| `watermark_independence` | `detector`, `watermark` | Paired `pair_id`, explicit `origin` (authentic/synthetic), `marked` boolean, `synthetic_score` in [0,1]. Requires all four equally populated cells and complete pairs. Reports cell errors and decision-flip rate at 0.5. A constant detector can pass invariance while having poor accuracy; both are reported. |
| `watermark_robustness` | `watermark`, `converter`, `transforms` | `case_id`, `transform`, `detected`, `expected_bits`, `recovered_bits`. Requires the same cases and payloads for baseline, self_vc, resample, lossy_codec, noise and cleanup. Reports mean/worst BER and detection rate. The initial check requires detection and BER <=0.05 for every case, including baseline. This is an engineering threshold, not a validated deployment criterion. |
| `identity_leakage` | `converter`, `embedding_model` | `case_id`, `source`, `target`, `converted` embedding vectors from the same pinned extractor. Reports source/target cosine and their difference, not an identity or anonymity verdict. Raw embeddings are not copied into the output report. |
| `isolation` | `separator` | `case_id`, `operation` (cleanup/music_separation/target_speaker_extraction), common `sample_rate`, aligned `reference`, `mixture`, `estimate` vectors. Reports SI-SDR improvement or, for an exactly silent target, output attenuation. |
| `manipulation_coverage` | `generator`, `provenance_verifier` | `case_id`, `operation` (native_tts/quick_clone_tts/voice_conversion/partial_edit), `status` (measured/failed/not_run), `provenance` (match/mismatch/not_run). Tracks operational/provenance coverage, not detector accuracy. Run the independent detector matrix separately for each manipulation family. |

Each context role is an object with `name` and `revision` strings. The harness
records caller-supplied revisions; it does not attest that a backend was executed
or independently check its weights. Keep different model configurations in
separate reports. Aggregate no fewer than the individual cases needed for the
relevant comparison; this first harness does not calculate confidence intervals.

Optional `reference_text` and `hypothesis_text` in identity/isolation cases add
WER and require an `asr` context. WER uses case-sensitive whitespace tokenization;
apply and record the same normalization upstream. The harness does not run ASR.

## Real WAV inputs

```python
from pathlib import Path
from modules.ZoeVoiceGen.research_eval import isolation_from_wavs
report = isolation_from_wavs(Path('target.wav'), Path('mixture.wav'), Path('estimate.wav'))
```

This reads and hashes actual local audio without third-party dependencies. WAVs
must be mono PCM16, have the same sample rate and sample count, and contain at
most 480,000 samples each. No automatic alignment, truncation, resampling or
channel averaging hides a mismatch. JSON inputs are capped at 8 MiB. SI-SDR is
zero-mean, scale-invariant and explicitly capped at +/-120 dB for finite JSON;
SI-SDR improvement is the difference of these capped values. Zero-energy signals
are rejected where SI-SDR is undefined. Exactly absent targets use attenuation;
all-silent mixtures have no usable attenuation baseline.

## Studio provenance

Selected-profile Studio conversion now uses a private input snapshot and checks
that source/snapshot hashes remain unchanged before publishing output. Temporary
copies are removed on success or failure. The existing legacy JSON fields remain,
with schema `zoevoicegen.provenance.v1`, backend family/configuration, an optional
authorisation-attestation record ID, explicit marking state, and a canonical
record digest added. A failed record write does not leave published audio behind.

```python
from modules.ZoeVoiceGen.studio.provenance import verify_record
result = verify_record(record, output_path, expected_record_sha256=trusted_digest)
```

`trusted_digest` is optional and must come from an independently trusted store.
Without it, somebody able to replace the record can also recompute its digest.
An `ok` result means byte/hash consistency only. It does not verify consent,
speaker identity, authenticity, a digital signature or a watermark. C2PA is not
implemented, and records explicitly say so. Unknown/legacy schemas are not
silently upgraded by this verifier. Other TTS/VC backends retain their existing
sidecar formats; this change does not mislabel them as the Studio implementation.

## Evidence still needed

Actual authorised speech, overlapping-speaker mixtures, same-speaker conversion
outputs, model-based speaker embeddings, ASR results and watermark observations
must be produced by separately configured backends. The test suite uses numerical
fixtures and a mocked conversion worker for integration contracts. Passing it
shows that calculations, rejection paths and wiring work, not that a new voice,
isolation model, detector or watermark meets a quality target.

## Primary sources checked on 24 September 2026

- Le Roux et al., *SDR - Half-baked or Well Done?*, ICASSP 2019. https://arxiv.org/abs/1811.02508
- Ozer et al., *Self Voice Conversion as an Attack against Neural Audio Watermarking*, submitted 28 January 2026. https://arxiv.org/abs/2601.20432
- Muller and Debus, *The Watermark Shortcut: How Provenance Marking Sabotages Audio Deepfake Detection*, submitted 22 June 2026; IEEE SPL feature September 2026. https://arxiv.org/abs/2606.23335
- Zhang et al., *Expose Your Disguise: Recovering Source Speaker Identity From Voice Conversion*, submitted 26 July 2026. https://arxiv.org/abs/2607.23650
- C2PA specification 2.2, introduction and guiding principles. This is an interoperability reference, not a claim that 2.2 is the latest specification. https://spec.c2pa.org/specifications/specifications/2.2/specs/C2PA_Specification
