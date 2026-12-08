# ZoeSpeech RC12 — combined cognitive regression validation

Initial inspected PR #422 head: ad620e8a30cc1747e322d14382a65b28a0e72ce7.
All ten GitHub workflows reported failure. Runtime validation, cognitive
offline validation and character continuity job logs returned 404
BlobNotFound; failure causes are unknown. Do not mark the release ready.

## Reproduced integration defects and fixes

A combined local test fixture exercises one private Memory store with
conversation history, long-term preferences, style, personality modes,
and dependent objectives, including reload and expiry. Two of its six
initial cases failed: unsuccessful clear and style writes changed the
live state while the previous disk state survived. These were fixed
with rollback on failed saves. The same protection covers recording,
pinning, forgetting, style reset and expiry pruning. Goal and mode
updates retain their prior rollback protection. Eight integration cases
now pass, including simulated write failure and subsequent successful
save. Owner-reported milestones do not silently complete objectives.

The runtime also handles memory command storage exceptions with an
explicit failure result and prevents /memory and /style commands from
being sent to the cognitive model when local memory is disabled.
These runtime changes have not been executed in the local fixture.

## Measured results

Combined staged local source subset, not a full repository checkout:
- Python: 104 tests passed (96 prior cases plus 8 new integration cases).
- Node: 17 tests passed (conversation and mocked voice playback).
- Total: 121 passed, zero failures or skips in the final run.

The initial 96+17 run passed; the new six-case integration run reproduced
two failures before the patch. The final run includes all eight cases.
The local modules and tests were assembled from prior verified snapshots;
the changed memory module and integration test match Git blobs
19797d42666e4a793e41b5219d84bb865aa3caf0 and
0e0433a9bbe4ad1a892dfa537331b7c3e445cdc3 respectively.
The RC8 strategy tests still use a fail-closed stub for the unused
verified outcome validator and empty outcome evidence; they are not a
test of actual development outcome ingestion. Browser audio and wake
models use mock callbacks; prosody tests use synthetic signals. Disk
failure is simulated by patching the writer, not inducing filesystem
failure after rename. Full HTTP, actual cognitive model, audio devices,
avatar continuity, native macOS and CI remain unverified.

Reproduce the focused Python tests in the full repository with unittest
discovery for the following files (plus their dependencies):
test_conversation_memory.py, test_conversation_style.py,
test_cognitive_memory_integration.py, test_experience_memory.py,
test_goal_memory.py, test_personality_persistence.py,
test_personality_profile.py, test_predictive_readiness.py,
test_reflective_learning.py, test_strategy_comparison.py,
test_zoespeech_prosody.py, test_zoespeech_wake_release.py.
Node: node --test tests/zoespeech_conversation.test.js tests/zoespeech_voice_output.test.js

No new dependency, paid API, deployment or merge. Next release work
should prioritize full runtime integration and resolving actual CI
failures rather than introducing further intelligence features.
