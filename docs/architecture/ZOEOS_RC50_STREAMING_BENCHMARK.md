# RC50 — streaming versus batch benchmark

The research-only voxlock_stream_benchmark uses a dedicated resident
StreamingIsolation instance and compares its whole-file isolate call
against fresh explicitly enrolled streaming turns with 10 ms, 40 ms,
and irregular (1, 127, 512, 2048, 16000 samples) packet schedules.
Use only a dedicated session, not a shared live session. No alignment
shift, resampling, truncation or normalization of output to conceal
differences. The RC49 exact flush and pending-sample limits remain.

Example after trusted RC47 provisioning and RC48 preflight:
    python -m modules.ZoeVoiceGen.voxlock_stream_benchmark /local/models/voxlock mixture.wav enrollment.wav --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST

Reports normalized float32 input, enrollment, batch and streaming
SHA-256 fingerprints, sample count, peak and RMS error, maximum
difference in sample-to-sample jumps at emitted chunk joins, maximum
outstanding samples, first-output input sample count, enrollment,
flush and push timing (p95 and maximum), count of push calls exceeding
their own input duration, and elapsed real-time factor. CLI additionally
reports model digests and initial model load time. The stream wall
time includes enrollment and flush, not initial loading; input is
processed as fast as possible, not paced in real time. These are
offline service-time observations, not end-to-end microphone latency.
The exploratory parity thresholds are peak error <=0.001 and RMS
error <=0.0001; no timing acceptance gate. Identical silent outputs can
meet parity, but are not quality evidence. All schedules must pass
for parity_met_for_review. A failed inference yields benchmark_failed
and no production readiness. No hard inference timeout is introduced
inside this process; run under a trusted external timeout if needed.
No audio output persisted. No live activation, browser connection,
or production configuration changes.

## Executed checks

Copied RC49 selected fixture into /mnt/data/zoe_rc50 and executed:
    python -m unittest discover -s tests -q

30 tests passed (0.292 seconds), including ten RC48, ten RC49 and
ten new RC50 cases. The new tests use the actual RC49 lifecycle with
a simulated engine (384-sample holdback, half-amplitude transform).
All three schedules yield exact batch parity on that control;
deliberately changed gain fails parity. Also tests output joins,
timing fields, pending accounting, fresh state, failure cleanup,
existing busy session preservation, silent output caveat and invalid
batch alignment. This fixture contains extracted unchanged RC46
helpers rather than the full repository. Exact tested and committed
new files:
- voxlock_stream_benchmark.py: 3cd6c7a6e8613ad0eb927c65f0ed184bd0cdde7e
- test_voxlock_stream_benchmark.py: 5c2f20fdf09eeb0181157b1dbc60c9bdcba4744c

Environment inspection: NumPy and huggingface_hub available;
voxlock, onnxruntime and onnx unavailable. No actual model execution,
quality measurement, hardware test, dependency installation, paid
compute or model download. RC45 quality and RC48 genuine inference
remain mandatory before considering activation. Next: run actual
model benchmarks on a connected trusted host; prioritise resolving
CI and provisioning blockers rather than expanding unvalidated
runtime integration.
