# RC71 — strict speech smoke evidence validation

RC70 accepted an otherwise matching child result without checking the
complete metrics schema, so malformed or nonfinite data could either
be counted as completed or break final JSON serialization. RC71
validates the exact RC58 metrics-only response, rejects extra fields,
duplicate JSON keys, nonfinite or out-of-range numbers, inconsistent
timings and real-time factors, invalid word counts and invalid RSS.
Reads at most 64 KiB plus one byte from a temporary stdout file;
this limits parsed data, not temporary-file disk usage. The trusted
child still has the existing 65-second outer timeout. No text or
production readiness claim is accepted by the report validator.

Executed locally on Python 3.13.5:
    python -m unittest discover -s tests -v
Seven focused report-validator tests passed in 0.001s, using synthetic
report dictionaries, not model inference. Also ran the actual RC69
WAV package through the verify CLI; both pinned inputs passed checksum,
PCM format and silence/non-silence checks (exit 0).
Exact local source and test blobs matched the committed versions:
- 01a7f520a86c53dd06abba015a5131b6da33bff2
- 20535ab81a85280375e03cc08166d4ded467d4ea

Fresh environment checks: torch and numpy import specs available;
whisper, onnxruntime, transformers and optimum absent; DNS failed
for PyPI, Hugging Face and the upstream Whisper model host. No
Desktop Commander devices connected. At inspected RC70 head
c5c2cb2643463869aa2814bd0e9b98cb57b347e1 all 14 reported PR workflow
runs failed, including VoxLock offline contracts run 45751664057.
Root cause not established. No full suite, real inference, successful
child-process report integration or fresh CI pass claimed.
No dependency installs, paid compute, deployment or merge.
Next: provision a trusted connected host and run existing RC58/70
native and ONNX smoke tests; avoid additional mock layers.
