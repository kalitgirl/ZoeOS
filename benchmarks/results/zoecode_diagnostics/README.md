# ZoeCode request-propagation diagnostics — 24 September 2026

Two complete real-endpoint diagnostics used the pinned Qwen2.5-Coder-1.5B-Instruct
Q4_K_M model, with one attempt per public development task. The second run
preserved the original request through planning and implementation and explicitly
requested updated full-file content.

| Task | Before: `a54e697` | After: `abdb704` |
| --- | --- | --- |
| `clamp` | Passed | Passed |
| `stable_unique` | Unchanged source rejected | Passed |
| `merge_counts` | Unchanged source rejected | Unchanged source rejected |
| Passed attempts | 1/3 | 2/3 |

- [Before: run 35946447931](2026-09-24-before/README.md), with original receipts.
- [After: run 35947728694](2026-09-24-after/README.md), with original receipt data.
- [Receipt provenance and report checksums](provenance.json).

These are observations from a tiny public suite, not a compatible paired
performance comparison. The first runner used AMD EPYC 7763; the second used
Intel Xeon Platinum 8573C. Source fingerprints also differ. No latency delta or
statistical improvement is claimed; repeated runs and broader held-out tasks
are still needed. Checksums establish internal integrity, not independent
attestation of the server-loaded weights.

The concrete code improvement keeps the caller's wording available after the
model creates its spec and plan. Six new synthetic regression tests cover
propagation through the real coordinator, context isolation/reset, and continued
rejection of unchanged content and incorrect hashes. All 71 harness tests and
the full runtime, source-snapshot, ZoeSurfaceCorrect and real Docker workflows
passed on the evaluated after-change commit.

The remaining blocker is `merge_counts` returning the input unchanged. The
highest-value next experiment is one bounded retry supplied with the host's
validation failure, followed by the same strict validation and Docker grading.
It must record first-attempt and retry outcomes and total cost separately, and
must be evaluated on additional tasks. This retry is a proposed next step, not
implemented or scored by these runs. Raising token limits is not supported by
the present evidence: all calls in both diagnostics reported normal stops.

These results do not update the older run's unknown error reasons, complete the
separate in-progress 7B baseline, measure open-ended tool use or resources, train
ZoeCode weights, or establish Codex parity or superiority over local models.
