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
