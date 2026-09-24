# ZoeCode diagnostic: unchanged implementations

Observed on 24 September 2026 in [run 35946447931](https://github.com/kalitgirl/ZoeOS/actions/runs/35946447931),
job `107465345195`, source commit `a54e697c2c7d490231c78ee8cce08cfd731951d0`.
The run completed successfully as a diagnostic, with **1/3 functional attempts passing**.
These three JSON files were recovered unchanged from the completed job's
`ZOECODE_EVIDENCE_BEGIN` / `ZOECODE_EVIDENCE_END` receipts. The model report checksum,
workload/summary validation, manifest digest and source fingerprint at that source
commit were verified before changing the host or evaluator.

| Public task, one attempt each | Observed outcome | End-to-end seconds |
| --- | --- | ---: |
| `clamp` | Valid preview, functional tests passed | 57.6031 |
| `stable_unique` | Rejected: `no_effective_change`, implementation stage | 54.6794 |
| `merge_counts` | Rejected: `no_effective_change`, implementation stage | 62.6015 |

Both rejected outputs contained unchanged file contents. Schema, planned path,
operation and base-hash checks precede this rejection in the pinned coordinator.
Their generated Python was not executed. All nine model calls returned objects
and reported `finish_reason: stop`; no token truncation was reported.

The model was pinned Qwen2.5-Coder-1.5B-Instruct Q4_K_M, using CPU llama.cpp b11115,
8,192-token context, 1,024 output-token cap, temperature/seed zero and four
requested threads. The probed runner was AMD EPYC 7763, two logical CPUs and
8,323,973,120 bytes physical RAM. Host capacity is not model peak memory. See the
profile and session for exact artifact/image/runtime hashes and launch settings.
The session elapsed 199.3986 seconds; report p50/p95 are 57.6031/62.6015 seconds.

This is a public three-task, single-repeat development diagnostic, not a held-out
benchmark or model ranking. It does not retrospectively diagnose the six generic
preview errors in the 23 September run. Source, hardware and repeat count differ
from that run, so no latency improvement or paired regression delta is claimed.
Loaded weights are not independently attested. No tool-use, energy, peak model
memory, Codex parity or local-model superiority was measured.

Reproduce from the source commit using the pinned manifest, an already provisioned
grader image, and the supervised launcher documented in
[`docs/ZoeCode_BENCHMARKS.md`](../../../../docs/ZoeCode_BENCHMARKS.md), with
`--diagnostic-model qwen25-coder-1p5b-q4km`. Different runner hardware must be
recorded and must not be treated as a compatible timing comparison.
