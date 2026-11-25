# RC45 — local isolation engine benchmark

RC45 adds an explicit offline evaluation command for the RC44 local
target-isolation bridge. It does not enable isolation, download models,
modify health flags, change the immutable ZoeVoiceGen release pointer,
or approve deployment. The benchmark runs only an already enabled and
configured trusted local backend. No target-separation checkpoint was
found in the inspected local workspace and model-cache locations in
this session; installed libraries alone do not establish a usable model.

Run from the repository root in a trusted local environment:

    python -m zoeos_integration.isolation_benchmark /private/corpus/manifest.json

The JSON manifest contains schema_version (integer 1), fixture_kind
(synthetic or authorised_recordings), model (the configured model
identifier), and cases (1–12 objects). Each case has id, group,
category, reference, mixture, reference_sha256 and mixture_sha256.
Categories: clean, competing_speaker, music, noise, target_absent.
WAV paths must resolve under the manifest directory; SHA-256 binds exact
file bytes. All files must be aligned mono PCM16 at 16 kHz, 1–4 seconds,
with matching frame counts. The target_absent reference is zero PCM;
other references must be nonzero. All input mixtures must be nonzero.
Duplicate case IDs or decoded mixtures are rejected. All cases are
loaded and validated before invoking the bridge. Corpus authorisation,
group independence, labels and actual alignment are caller obligations;
a supplied label or hash does not establish these facts.

The evaluator uses the existing ZoeVoiceGen research_eval isolation
metrics. It records SI-SDR improvement, absolute output SI-SDR or
target-absent attenuation, wall-clock duration through the bridge,
real-time factor, and an output PCM hash. No raw audio or paths in the
report. The exploratory criteria are output SI-SDR >=20 dB for clean
cases, SI-SDR improvement >=3 dB and output SI-SDR >=0 dB for mixed
target-present cases, attenuation >=20 dB for target-absent cases, and
wall-clock processing time <= audio duration for every case. At least
two distinct supplied groups in every category are required for
criteria_met_for_review. These small sample counts and thresholds are
engineering choices, not production or statistical acceptance criteria.
Failures remain in the report and prevent a positive evaluation.
A completely silent target-absent output is currently rejected by
RC44; the benchmark reports that failure rather than inventing an
attenuation result. A future explicit no-target contract is needed.

The measured wall-clock interval includes the existing bridge's health
and subprocess overhead, not a full browser/ASR turn. It is not a
measurement of CPU utilisation or independent proof of CPU-only
execution. The bridge's trusted-command and temporary-file limitations
remain. The configured model identifier is not a cryptographic weight
pin. No speaker identity accuracy, intelligibility, authentic voice
similarity, or real-world separation has been established. Use
authorised recorded test material and a provisioned model for further
validation. Do not commit private corpus audio, reference audio, or
weights.

## Executed verification

Copied the RC44 selected fixture to /mnt/data/zoe_rc45, staging the
existing research_eval metric functions used by the new harness
(the full research module was not staged). Ran:

    python -m unittest discover -s tests -p 'test_*.py' -q
    node --test tests/*.test.js

81 Python tests (20.398 seconds) and 35 JavaScript tests passed:
116 total, including 11 new benchmark tests. These use synthetic
aligned PCM, mocked ideal output, and one actual RC44 subprocess
transport with a deliberately ineffective test worker that claims
successful extraction but returns the mixture unchanged. The harness
correctly reports criteria_not_met with 0 dB SI-SDR improvement.
This is negative-control evidence for the benchmark, not model quality.
Both new committed blobs match their tested local versions:

- isolation_benchmark.py: 8c49dbf23129571dfd16c9212b88044df4b4a376
- test_isolation_benchmark.py: cbd27e76453874d8c00af03a8fe760bc88b88a1e

Full repository and CI validation, live microphone testing, a real
target-extraction model, and measured intelligibility remain pending.
No additional paid calls, dependencies, model downloads, merge,
deployment or release approval.
