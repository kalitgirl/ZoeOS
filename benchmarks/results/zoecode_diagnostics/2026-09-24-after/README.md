# ZoeCode diagnostic after preserving the original request

Observed on 24 September 2026 in [run 35947728694](https://github.com/kalitgirl/ZoeOS/actions/runs/35947728694),
job `107469310519`, source commit `abdb70474c92b605ec4b9247c78f428acfeaff81`.
The diagnostic completed with **2/3 functional attempts passing**.
The report, profile and session retain the JSON data recovered from the completed
job's marked receipts. Report checksum, workload/summary consistency, manifest
digest and source fingerprint were verified against the evaluated code. See
[`../provenance.json`](../provenance.json) for provenance and report checksums.

| Public task, one attempt each | Observed outcome | End-to-end seconds |
| --- | --- | ---: |
| `clamp` | Valid preview, functional tests passed | 54.8264 |
| `stable_unique` | Valid preview, functional tests passed | 58.4340 |
| `merge_counts` | Rejected: `no_effective_change`, implementation stage | 73.0385 |

All nine model calls returned objects and reported `finish_reason: stop`.
The model/runtime/image pins, four requested threads, 8,192-token context,
1,024 output-token cap and temperature/seed zero are recorded in the receipts.
The CPU was Intel Xeon Platinum 8573C with two logical CPUs and 8,322,932,736
bytes physical RAM. The session elapsed 214.9511 seconds and model startup took
1.5154 seconds. End-to-end p50/p95 were 58.4340/73.0385 seconds, including failed
attempts. Physical RAM is host capacity, not measured model peak memory.

The source change passes the original request through the local model's later
stages and asks explicitly for updated full-file content. It applies to the host
as well as the evaluator. Existing no-op, schema, path and base-hash checks still
reject invalid previews. No generated output was repaired or automatically
applied. This source also preserves the prepared-Evolution host changes already
merged on main before the diagnostic; the benchmark uses the same published
v1.0 coordinator as before.

`stable_unique` passed in this run after failing before the change. `merge_counts`
remains unresolved. This observation comes from one attempt on each of three
public development tasks, not a held-out evaluation or controlled ablation.
Source fingerprints and CPU models differ, so `evaluate compare` must reject
these runs as incompatible. No speed improvement, resource-efficiency gain,
general coding/tool-use accuracy, local-model superiority or Codex parity is
established. The model is existing Qwen weights; no new model was trained.

To reproduce, check out the evaluated commit and use the supervised launcher
with the pinned manifest and `--diagnostic-model qwen25-coder-1p5b-q4km`. See
[`docs/ZoeCode_BENCHMARKS.md`](../../../../docs/ZoeCode_BENCHMARKS.md) for prerequisites
and the container boundary. Hardware differences must be recorded.
