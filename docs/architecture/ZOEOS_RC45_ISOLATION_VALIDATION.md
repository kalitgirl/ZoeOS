# RC45 — offline target-speaker isolation validation

The standalone isolation_validation module measures a trusted,
explicitly supplied local ZoeVoiceGen-compatible CLI on aligned WAV
triplets. It is an offline research path, not a bypass of RC44 runtime
readiness. It never writes configuration, readiness flags or release
pointers. It does not require a production readiness claim to evaluate a
candidate. The candidate must report the requested operation, model
identifier and target-extraction result metadata; these claims are
not independent attestation. The actual output is evaluated regardless
of the metadata's assertion of successful extraction.

Example (use only a reviewed local worker with authorised recordings):
    python -m modules.ZoeVoiceGen.isolation_validation manifest.json MODEL_ID -- /path/to/trusted/worker

Manifest JSON: schema_version=1, enrollment (relative WAV path), cases
(list of objects with exactly id, category, reference, mixture).
Categories: competing_speech, music, noise, target_absent.
All WAVs are aligned mono 16 kHz PCM16, 1–30 seconds; separate
enrollment is 5–30 seconds. Target-absent reference must be all-zero;
mixtures must be nonzero. Target-present clean reference must differ
from mixture. The manifest, paths and exact duplicate mixtures/IDs are
checked before execution. Up to 16 cases and 120 seconds of total test
audio. Use genuinely independent recording sessions and realistic mixes;
exact duplicate rejection cannot prove independence or prevent near
duplicates. Clean reference is never included in worker input files.

Reuses research_eval.isolation_metrics. Reports SI-SDR improvement
relative to mixture, target-present output/reference energy ratio in
dB, target-absent attenuation, elapsed command wall time and real-time
factor including process startup. Exploratory quality criteria: at least
two cases in every category, >=3 dB SI-SDR improvement and output
energy ratio between -12 and +6 dB on every target-present case,
>=20 dB attenuation on every target-absent case. Silence is accepted for
target absence but fails for target presence. Failed cases remain visible
and cannot qualify. No ASR intelligibility measurement or latency
acceptance gate yet. Even passing this small exploratory suite is not
production readiness. No automatic promotion.

Each invocation gets private temporary input/enrollment/request/output
files; output length and PCM format must match. 45-second subprocess
timeout, bounded metadata reads, SHA-256 fingerprints on the manifest,
enrollment, mixture, clean reference and output. Model identifier is
supplied, not a verified weight fingerprint. Child is trusted and
unsandboxed; host must enforce offline operation and review code.
Temporary cleanup is not secure erasure, child-descendant termination,
or a total disk-write bound.

## Executed local verification

No prior RC44 local directory or model weights were available in this
session. Torch 2.10.0+cpu and SpeechBrain 1.1.0 were importable, but no
provisioned target-extraction checkpoint or authorised voice corpus was
available. No model was downloaded or installed.

Ran ten focused unittest cases in /mnt/data/zoe_rc45 with the new
benchmark, and a local extraction of the unchanged relevant
research_eval metric functions from the fetched repository source.
All ten passed (11.481 seconds); this is not a full checkout or rerun
of the previous 105-test suite. Both new files match committed blobs:
- isolation_validation.py: ce8da5e05824edb007e0cb5eff408103ffa191d1
- test_isolation_validation.py: 58e63056342e0afeee8080f4af0bb22c7882f834

Additional executed negative control: generated two separate eSpeak
target sentences, two competing synthetic voices and a separate
enrollment sentence, resampled to mono 16 kHz PCM16 using ffmpeg.
Mixed each target with competing speech, synthetic tonal interference
(a music proxy), or seeded noise; also generated two target-absent
cases. The local pass-through CLI copied its input and claimed
successful extraction. All eight waveforms were measured: six
target-present cases gave exactly 0 dB SI-SDR improvement, two
target-absent cases gave exactly 0 dB attenuation. Zero of eight met
quality criteria. This confirms rejection of the no-op control, not
the quality of an actual isolation model. Unit tests also use an
oracle returning the known clean target to exercise the positive
measurement path; that oracle is not a separation algorithm.

Next: provision and pin a genuine local target-conditioned extraction
model, collect authorised held-out recordings and run this benchmark
plus matched ASR WER and real-device CPU latency measurements. RC44
remains disabled by default. No paid API, new dependency, merge or
deployment.
