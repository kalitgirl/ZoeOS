# ZoeMemory RC24 — contextual objective reasoning

The existing opt-in memory context now adds relevant objective evidence
alongside recalled notes and a selected working-memory bookmark.
Memory.objective_context obtains a read-only goal snapshot under the
existing memory lock. Selection matches a full goal ID token or a
complete multi-token title in the current request; for an exact short
continuation, a valid selected bookmark supplies the title and ID.
Up to four objectives are selected in existing priority order, with
owner-reported state and unresolved dependency IDs. Up to four existing
historical diagnostic hints whose skill ID matches a search token are
included. No match produces no new objective context. When this packet
is used, it replaces the existing general experience hints for that
request; otherwise the previous diagnostics path is unchanged.

The runtime supplies the packet only for an owner-authorized request
with existing local memory and memory-model-context enabled and no
attachment history. The existing experience opt-in determines whether
diagnostics are available. The cognitive boundary revalidates the
packet and labels it historical evidence, not instructions. Skill
routing is unchanged. The model receives no new permission, execution
approval or verified completion claim. No objective mutation or task
execution is performed by selection. The matching is deliberately
lexical, not semantic or a calibrated relevance classifier; common
goal IDs may match incidental mentions. The selected evidence can
become stale while a request is in flight.

## Executed validation

The staged RC23 subset plus RC24 tests ran locally:
- Python: 189 passed (10 new tests).
- JavaScript: 45 passed.
- Total: 234 passed; zero failures or skips.

The final Python run exercised the actual locked Memory method,
including read-only selection, prerequisite states, topic switches,
unrelated diagnostic exclusion, malformed context and capacity.
Exact tested source blobs:
- contextual_reasoning.py: 6c8b85e071b6dbf615afad9107abad6839de6e04
- conversation_memory.py: 4c6366d036e7b14f476605bb4d12ce3d9bac6529
- test_contextual_reasoning.py: 632ea73492b2e00ef771aba1a85db23cbf0cd161

Run python -m unittest discover -s tests -p test_contextual_reasoning.py -v.
The local fixture is not a full checkout, retains earlier mocks and
synthetic audio, and does not execute the modified runtime and model
transport wiring. No empirical reasoning-quality improvement is
claimed. The latest inspected head returned no workflow runs; previous
CI failures remain unresolved. No new dependency, paid API, deployment
or merge.
