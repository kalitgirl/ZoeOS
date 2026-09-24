# Initial ZoeCode CPU baseline evidence — 23 September 2026

The [real-model run](https://github.com/kalitgirl/ZoeOS/actions/runs/35800080608)
finished **incomplete** (job exit 2). One model produced a complete report; the
second hit its allotted time limit. This is not a successful paired comparison.
The four receipt JSON files here are unchanged extractions from that job's log,
not synthetic responses or newly reconstructed results.

Evaluated source: [`3b6c9532127f63de7ae9e401f6502bc05078f5d8`](https://github.com/kalitgirl/ZoeOS/commit/3b6c9532127f63de7ae9e401f6502bc05078f5d8).
The accompanying `provenance.json` records file hashes and validation performed
before changing the evaluator. It is an integrity record, not an attestation.

## Measured results

| Model (Q4_K_M) | Result | Attempt p50 / p95 | Server startup |
| --- | --- | --- | --- |
| Qwen2.5-Coder-1.5B-Instruct | 3/9 passed; complete | 64.03 s / 77.38 s | 1.50 s |
| Qwen2.5-Coder-7B-Instruct | Incomplete; no score | Not available | 37.57 s |

The nine 1.5B attempts are **three public tasks, each repeated three times**:

| Public task | Passed | Observed failure boundary |
| --- | --- | --- |
| `clamp` | 3/3 | None; Docker functional grading passed |
| `stable_unique` | 0/3 | Preview rejected after implementation response, before grading |
| `merge_counts` | 0/3 | Preview rejected after implementation response, before grading |

All 27 recorded model calls returned objects and reported `finish_reason: stop`.
There is no observed output-token truncation. The six rejected previews record
only `CodingPreviewError`; their exact validation reasons are **unknown**.
Do not assume that they failed functional tests or had a particular hash error.
Latency includes both successes and failures, so it is not latency per solved
task. The reported 33.3% is this smoke-suite attempt result, not general coding
accuracy; repetitions do not establish independent-task confidence intervals.

The 7B artifact was downloaded, hash-verified and started. Its evaluation then
hit `time_budget_exhausted`. The old runner did not persist in-flight attempt
reports, so completed-attempt counts, partial correctness and latency are not
recoverable from these receipts. A missing result is not a zero-percent score.

## Conditions and limits

- One CPU-only runner: Intel Xeon Platinum 8370C, **2 logical CPUs**,
  8,322,936,832 bytes physical RAM. This is host capacity, not peak model memory.
- Both launches requested **4 threads**, one slot, zero GPU layers, prompt-cache
  RAM disabled, 8,192 context tokens, 1,024 output tokens, temperature/seed zero,
  three repeats, 300-second request deadline. Four threads on this two-CPU runner
  is a configuration concern, not proof of the cause of the timeout.
- Verified llama.cpp b11115 archive; exact model revisions, weights hashes,
  grader digest and image ID are in the receipts and the pinned source manifest.
- Session elapsed: 2,080.46 seconds. The launcher shares a 35-minute budget
  between downloads, startup and evaluation, reserving cleanup/report time.
- General tool use, peak model RAM/VRAM, energy, TTFT and decode throughput were
  not measured. There is no valid paired baseline, regression trend, comparison
  with the strongest local models, or evidence of Codex parity/superiority.
- No new model weights were trained. This measures ZoeCode's existing proposal
  pipeline using third-party local models on a tiny public development suite.

## Highest-value next improvement

**Preserve progress and record specific, redacted rejection categories before
changing prompts or models.** Six unknown preview rejections and the absent 7B
report currently prevent a defensible diagnosis. The follow-up implementation
adds sealed attempt checkpoints, unscored interruption receipts and fixed
failure codes/stages. It does not relax any schema, path or base-hash check.
It cannot retroactively identify this run's rejection reasons.

For a later measured rerun, predeclare hardware/thread settings and a workload
that both models can complete within the budget. If changing settings or the
harness, run both models afresh and keep this older cohort separate; do not
compare incompatible reports or replace this failed session with a better run.

## Verify the retained evidence

From the repository root:

```bash
python - <<'PY'
from pathlib import Path
from benchmarks.zoecode import evaluate as b

root = Path('benchmarks/results/zoecode_cpu/2026-09-23')
p = b.read_json(root / 'provenance.json')
for name, expected in p['files_sha256'].items():
    assert b.file_digest(root / name) == expected, name
r = b.read_json(root / 'qwen25-coder-1p5b-q4km.report.json')
b.validate_report(r)
s = b.read_json(root / 'session.json')
assert r['source_sha256'] == p['evaluation_source_sha256']
assert s['git_commit'] == p['evaluated_commit']
assert s['status'] == 'incomplete' and s['comparison'] is None
print('Verified retained receipts; paired model comparison remains unavailable.')
PY
```

To reproduce inference, use the **evaluated commit** and its documented pinned
manifest/runtime, not a later modified harness. Runner CPU scheduling and shared
hardware can still affect timings. The current harness intentionally has a
different source fingerprint because it adds diagnostic checkpointing.
