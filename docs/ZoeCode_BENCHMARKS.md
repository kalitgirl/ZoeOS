# ZoeCode: first reproducible local-model evaluation

This opt-in runner evaluates the existing v1.0 proposal coordinator on three
original, public Python function tasks. It is a **development smoke suite**, not
SWE-bench, LiveCodeBench, a held-out dataset, or a general coding-model ranking.
It is a first evaluation step, not a new model or a claim of Codex parity.
The installed ZoeCode release pointer and production approval rules are unchanged.

## What it measures

- Three-stage prompt/spec/plan/implementation generation through the same local
  JSON-schema transport used by the host.
- Existing schema, allowed-path, content and base-hash checks.
- Functional outputs and input non-mutation, compared by the host against
  fixed test cases. Every failed attempt remains in the denominator.
- End-to-end p50/p95 wall time (nearest-rank), including generation and container
  grading. Per-stage request timings and optional server-reported token counts.
- Paired regressions between complete runs with identical suite, harness,
  grading image, hardware description, runtime version, context and settings.

There are no automatic tool calls, live project edits, training, merges, model
downloads, container pulls, API keys, or cloud fallbacks. The reported model file
hash is measured locally before and after a run; it does **not** attest that the
server actually loaded that file. Runtime, context, quantization and hardware are
operator declarations. Record offload/batch settings and serving configuration
in those descriptions consistently. Model name, weights and quantization may
differ for model comparisons; other settings must match.

## Run after local prerequisites are ready

Requires Python 3.11+, a running llama.cpp-compatible local server with `/health`
and JSON-schema chat completions, and a trusted local Docker image containing
`python`. Start/configure those separately. This command will not provision them.
Only numeric loopback HTTP model URLs are accepted; proxies and redirects are
disabled. Each model request has an absolute deadline, including response headers
and body; a server trickling bytes cannot extend that deadline. Benchmarks use
temperature 0, seed 0 and max_tokens 2048 by default.
The server may not honor seed deterministically; repeats are still required.

Copy `benchmarks/zoecode/profile.example.json` to a private location and replace
all placeholders. Calculate your GGUF hash with `sha256sum` (Linux) or
`shasum -a 256` (macOS). For a trusted, already-installed Python container image,
obtain its immutable local image ID with `docker image inspect --format
'{{.Id}}' YOUR_IMAGE`. A mutable tag alone is rejected. No weights are bundled.

From the repository root (replace the paths and image ID):

```bash
python -m benchmarks.zoecode.evaluate run \
  --profile /path/to/model-profile.json \
  --weights /path/to/model.gguf \
  --grader-image sha256:YOUR_64_CHARACTER_IMAGE_ID \
  --repeats 3 \
  --output /path/to/zoecode-run-001.json
```

The output path must not exist. Keep run reports outside the source tree or under
the already-ignored `.zoeos_runtime/` directory. A complete run exits 0; blocked
or incomplete runs exit 2 and never receive an aggregate resolved score. Invalid
command/configuration inputs can fail before a usable report is produced.
Endpoint loss during generation marks the run incomplete, preserving completed
attempts without converting the outage into a model failure score. Malformed
generated responses still count as failed attempts. A missing or changed model
artifact at the final integrity check also prevents an aggregate score.
Three tasks × three repeats = nine attempts, not nine independent coding tasks.
There is no warm-up excluded from timings; the first measured request can include
model loading. Record equivalent starting conditions for baseline comparisons.

```bash
python -m benchmarks.zoecode.evaluate compare previous.json current.json
```

Comparison refuses synthetic tests, incomplete runs, changed evaluation code,
mismatched conditions, duplicate/missing attempts, edited checksums and inconsistent
summary counts. Checksums detect accidental changes, not dishonest provenance.
Reports deliberately omit prompts, generated source, diff text, raw exceptions,
container output, credentials and file paths. Keep hardware labels non-sensitive.

## Execution boundary

Generated source only enters a fresh disposable fixture, never the project.
The Docker worker is non-root with no network, a read-only root and mounts,
dropped capabilities, no-new-privileges, one CPU, 128 MiB memory and 32-process
limits. Output is capped at 64 KiB and each container call at 15 seconds. The
runner removes its named container after success, error or timeout. Unconfirmed
cleanup blocks the run. Only candidate source and the fixed worker are mounted;
the repository, expected answers, credentials and Docker socket are not mounted.
No host execution fallback exists if Docker is absent or the trusted canary fails.
These limits follow [Docker's run controls](https://docs.docker.com/engine/containers/run/).
Use a disposable, patched evaluation machine: containers share a kernel and are
not protection against all kernel exploits. Only use images you trust.

Expected values remain on the host. A candidate exiting 0 without correct JSON
observations fails. This tiny public suite is easy to overfit; passing it cannot
establish general ability or resistance to benchmark gaming.

## Explicitly not measured yet

Time-to-first-token, decode throughput, model RAM/VRAM, energy, open-ended tool
use, production apply safety, and held-out repository-level task success are
`null`, not zero and not inferred from container limits or compilation. No claim
of Codex parity or superiority over local models can be emitted by this runner.

## Validate the harness without a model

```bash
python -m unittest discover -s tests -p 'test_zoecode_benchmark*.py' -v
python tests/smoke_test_v101_zoecode_host.py
```

These use clearly labelled synthetic responses. They are harness tests, never
model scores. `tests/smoke_test_v101_zoecode_benchmarks.py` adds them to the
existing runtime CI smoke loop. These tests include actual loopback HTTP fixtures
for endpoint loss and trickled-response deadlines; those fixtures are not models.

## Real container integration gate

The separate **ZoeCode Docker grading** workflow provisions the official
`python:3.11-slim-bookworm` image on a disposable GitHub runner, resolves its
immutable image ID, then invokes the production `DockerGrader`. The evaluator
itself still never pulls an image. The provisioning tag may change between CI
runs; the evidence records the exact local image ID and repository digests used.
Use the recorded digest to provision the same image for a reproduction. Model
comparisons continue to require identical grading image IDs.

The 12 fixed checks cover all three public task solutions, wrong/missing/malformed
answers, syntax errors, input mutation, non-root execution, read-only mounts/root,
dropped capabilities, no-new-privileges, absence of network interfaces other than
loopback, absence of the Docker socket, memory/output/time limits, and cleanup.
No generated source executes on the host. The workflow has read-only repository
permissions and fails if Docker, the image, the canary or any check is unavailable
or incorrect. It uploads `zoecode-docker-evidence.json`, including source hashes,
image identity, platform, individual check results and timings, for 30 days.

To run the same checks with an already-provisioned trusted image:

```bash
python tests/integration_zoecode_docker.py \
  --grader-image sha256:YOUR_64_CHARACTER_IMAGE_ID \
  --output /path/to/zoecode-docker-evidence.json
```

The output is explicitly labelled `container_integration` with a null model
capability score. A passing gate verifies the tested container grading path on
that runner; it does not measure an AI model or prove universal sandbox security.
Actual local-model runs remain necessary. Run two pinned models under identical
conditions before comparing capability; then expand to separately reported
held-out benchmark adapters.

## First real CPU baselines

`benchmarks/zoecode/cpu_baselines.json` pins the official Qwen2.5-Coder
1.5B-Instruct and 7B-Instruct Q4_K_M GGUF files, the llama.cpp b11115 Linux x64
archive, and the Python grading image. Model revision, exact byte count and
SHA-256 are fixed before the run. Both model cards identify Apache-2.0 licensing:

- [1.5B publisher revision](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/commit/2ab9f8f42af02fc212effaef7c4850c885e965f4)
- [7B publisher revision](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF/commit/13fb94bfda8c8cf22497dc57b78f391a9acb426a)
- [Pinned llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b11115)

These are a same-family size comparison selected for CPU execution, not a
comparison against the strongest current local models. Model files total about
5.8 GB of downloads. Only one model is loaded at a time. Initial provisioning
requires internet access; inference uses the locally launched CPU server and
needs no external inference API or key. This does not install a model on an
iPhone or train new ZoeCode weights.

The **ZoeCode real model baselines** workflow is opt-in. On a same-repository PR,
put `[zoecode-baseline]` in the latest commit's subject to request the run.
Ordinary PR commits skip the model provisioning/evaluation steps. The workflow
checks out the exact PR head, uses read-only permissions, and runs both models
sequentially on the same GitHub runner with identical settings:

- CPU only, four generation/prompt-processing threads, one server slot.
- 8,192-token context, 1,024-token response cap, temperature 0 and seed 0.
- Three repeats of each public task: nine attempts per model, at most 54 model
  calls total. Repetitions are not additional independent tasks.
- Prompt-cache RAM disabled; llama.cpp's standard startup warmup is retained.
- Per-request deadline of 300 seconds, a 75-minute session budget and an
  85-minute workflow limit. The original 35-minute session completed the 1.5B
  model but expired while evaluating 7B on the two-vCPU runner; it did not
  produce a valid paired comparison.

The launcher verifies downloaded hashes before loading, waits for its own local
server to become ready, and shuts it down before loading the second model.
It records startup separately from task wall time. It refuses an occupied model
port and uses the existing Docker-only grader for generated source. It retains
complete reports and incomplete-session evidence. Each completed attempt also
writes a fingerprinted, explicitly incomplete checkpoint. If a budget expires,
completed attempts remain available with a null aggregate score, and the session
still exits unsuccessfully. Checkpoints cannot enter a paired comparison.
A valid run can score zero;
there is no minimum-score filter or automatic tuning based on the answers.

Reports, model profiles, session metadata and any valid paired comparison are
uploaded as `zoecode-real-model-baselines` and printed in the run log for audit.
They contain no generated source, prompts, credentials or private project files.
Missing infrastructure or an interrupted model run must not be called a passing
benchmark. Resource-efficiency and general coding/tool-use claims still require
additional measurements and larger held-out workloads.

## Retained results and diagnostic checkpoints

The [23 September 2026 run](../benchmarks/results/zoecode_cpu/2026-09-23/README.md)
produced a complete 1.5B report (3/9 attempts passed) and an incomplete 7B run
(`time_budget_exhausted`). The old runner lost the 7B in-flight report. Those
original receipts remain unchanged; there is no paired comparison or regression
trend yet. They also record a two-logical-CPU host with four requested threads.
Do not infer the cause of the timeout or model peak memory from host capacity.

The supervised launcher now writes atomic, checksum-sealed report snapshots
before and after each attempt, as well as on return. Each snapshot is independent
of the active evaluator state. `active_attempt` records the task/repeat in flight;
it is not a completed or failed result. The existing `progress` callback remains
supported: every snapshot is explicitly incomplete and unscored until all
attempts, final integrity checks and model process cleanup finish. Only then does
the supervisor write the final complete report.
The direct `evaluate run` CLI still writes its report on return; these on-disk
checkpoints are provided by the supervised `run_baselines` launcher.

A handled session deadline preserves completed rows and an unscored interrupted
row with its stage, call timings and bounded observations. An unexpected
interruption propagates after saving available progress. A hard kill can preserve
only the last atomic incomplete checkpoint; it cannot
guarantee a final report or artifact upload. Comparison rejects all such receipts.
Unconfirmed model-process cleanup also invalidates any completed report. Disk
errors stop the run instead of becoming model-failure scores.

Each failed attempt now includes `failure_stage` and `failure_code`. Codes come
only from a fixed host-defined allow-list; unknown errors become
`validation_rejected`. Paths, model-supplied field names, exception suffixes and
raw source are discarded. This distinguishes, for example, malformed JSON from a
base-hash mismatch without weakening the existing validation. Old reports do not
have these details and must not have diagnoses filled in after the fact.

This is a reliability/observability change, not a measured increase in coding
ability. Test fixtures remain labelled synthetic; a new real-model run is required
to diagnose actual rejections and measure any subsequent model/prompt change.

## Short diagnostic run

For an observed rejection, the separate **ZoeCode local model diagnostics**
workflow runs the pinned 1.5B model once per public task. Request it explicitly
with `[zoecode-diagnostic]` in a same-repository PR commit subject. Its separate
concurrency group leaves an existing paired baseline run undisturbed. The
diagnostic has a ten-minute session budget and a fifteen-minute workflow limit;
it retains the same pinned artifacts, four threads, context, token limit and
Docker execution boundary. No attempt or task is selected based on its answer.

The runner's `--diagnostic-model ID` option accepts only a model already listed
in the pinned manifest, selects that one model and changes repeats to one. It
records effective settings, selected IDs and `supervised_local_cpu_diagnostic`
in the session, without editing the manifest. A complete diagnostic still
requires a valid complete real-endpoint report. It never emits a paired model
comparison and cannot establish a model-performance improvement. All receipts
are uploaded as `zoecode-local-model-diagnostic`; incomplete runs remain unscored.

## Original request propagation

The [24 September diagnostic](../benchmarks/results/zoecode_diagnostics/2026-09-24-before/README.md)
completed with one of three attempts passing. Both rejected implementations
returned unchanged source (`no_effective_change`), after schema and base-hash
validation. This diagnosis belongs to that run; the earlier generic rejections
cannot be retroactively assigned a cause.

The shared local-model adapter now receives the original user request during
planning and implementation, in addition to the generated spec and plan. The
normal host preview, both Evolution preview paths and evaluator use the same
scoped request context. It resets after exceptions and nested calls and does not share wording
between concurrent previews. The implementation instruction explicitly asks for
updated full-file content, while preserving the supplied path/operation/hash.
Generated responses are never repaired or given automatic approval.

This addresses a concrete information-loss risk: later stages previously had
only model-generated summaries. It does not establish that information loss
caused the observed unchanged-file outputs. The
[follow-up diagnostic](../benchmarks/results/zoecode_diagnostics/README.md)
completed with two of three attempts passing: `stable_unique` now passed, while
`merge_counts` still returned unchanged source. Both runs used one attempt per
task and different CPUs, so this is a development observation, not a paired
performance comparison. No-op, schema, path and base-hash checks remain in effect;
no published coordinator or release pointer is changed.
The source fingerprint now includes the host adapter as well as the model
transport and evaluator, so reports across this change form separate cohorts.
