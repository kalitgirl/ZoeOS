# ZoeEvolution RC29 — research-driven experiment proposals

The new research_experiment_bridge module explicitly connects RC28 private
research observations to the existing evolution_research.plan_experiments
function without changing the established research pipeline. An operator
selects one claim ID and supplies a local benchmark snapshot mapping it
to one capability. No claims, benchmark measurements or mappings are
invented by the bridge.

From a trusted local shell, while the runtime using that memory directory
is stopped (the private store does not support multi-process writers):

    python -m zoeos_integration.research_experiment_bridge \
      --memory-dir /path/to/private/memory --claim motion \
      --benchmark /path/to/benchmark.json

The command prints a JSON proposal report; redirect it to a private
location if required. Existing Memory loading may prune expired records.
The benchmark JSON must contain exactly schema_version (1), capability,
suite_id, revision (40 lowercase hexadecimal characters), observed_at
(UTC Unix seconds), passed, total, target and importance. Supply a real
benchmark result rather than guessed counts. Total must be 10–1,000,000,
passed must be an integer between zero and total, target between zero
and one, and importance greater than zero and at most five. Inputs are
limited to 16 KiB, duplicate keys rejected, observation age under 30
days, future timestamps rejected. The baseline is passed/total.
This schema is an explicit operator-supplied snapshot, not an automatic
adapter to every existing benchmark format. The fingerprint binds the
exact supplied bytes; it does not prove that tests ran, that the claimed
revision exists or that the benchmark is independent.

The bridge requires at least one retained supporting observation less
than 30 days old and refuses proposals if any retained annotation
contradicts the selected claim. The most recent supporting record is
selected deterministically; all retained provenance remains visible.
An absent claim, stale support, contradiction or non-positive gap returns
no experiment. The original planner computes priority as positive
(target - baseline) times importance. Each proposal has source URL,
excerpt fingerprints, supplied benchmark revision and snapshot SHA-256,
and explicitly requires independent evidence review, a pre-registered
acceptance threshold, a matched baseline/candidate suite and regression
checks before any promotion. These are suggested requirements, not an
enforced downstream execution gate. Output can contain private source
URLs and should remain private. Previously exported reports do not
disappear automatically when memory is forgotten.

No live retrieval, new model request, autonomous code change, approval,
execution, verified outcome or deployment. No automated benchmark
collection or model training. Existing ZoeEvolution permissions and
promotion gates are unchanged.

## Executed validation

In /mnt/data/zoe_rc29, copied the RC28 staged subset and added the exact
existing evolution_research.py plus bridge and tests. All 12 new Python
tests passed; the complete selected subset passed 242 Python and 45
JavaScript tests (287 total), zero failures or skips. Separately ran
a successful subprocess CLI smoke test using synthetic research and
benchmark inputs; it returned a proposal, not a measured improvement.

Exact Git blob hashes:
- evolution_research.py: 43db9e15c46bc0772b694d631f7dfa4c5e34b193
- research_experiment_bridge.py: dd52e81a4043c5dd99004d1032a70b98999f4d6f
- test_research_experiment_bridge.py: b66ce95a9ac4e3c10dea4bad874408620cd19433

Commands:
    python -m unittest discover -s tests -p 'test_*.py'
    node --test tests/*.test.js

The staged subset retains earlier mocks and synthetic audio. It is not
the full repository or an independent capability benchmark. Full CI,
native runtime integration and measured model improvements remain
unverified. No new paid API, dependency, merge or deployment.
